import os
import requests
import base64
import io
import re
import sqlite3
from google import genai
from google.genai import types
from abc import ABC, abstractmethod
from PIL import Image
from PIL.PngImagePlugin import PngInfo

# Extension-to-Pillow format mapping
_FORMAT_MAP = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}

def convert_image_format(png_bytes: bytes, target_ext: str, quality: int = 100, prompt: str | None = None) -> bytes:
    """
    Convert PNG bytes from the generator to the target format based on file extension.
    Embeds prompt metadata if provided.
    """
    target_ext = target_ext.lower()
    target_format = _FORMAT_MAP.get(target_ext)

    # If no conversion needed and no prompt to embed, return original bytes
    if (not target_format or target_format == "PNG") and not prompt:
        return png_bytes

    img = Image.open(io.BytesIO(png_bytes))

    save_args = {"quality": quality}
    output_format = target_format or "PNG"

    # JPEG doesn't support alpha; composite onto white background
    if output_format == "JPEG" and img.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.convert("RGBA").split()[3])
        img = background

    # Embed metadata if prompt is provided
    if prompt:
        if output_format == "PNG":
            metadata = PngInfo()
            metadata.add_text("prompt", prompt)
            save_args["pnginfo"] = metadata
        elif output_format in ["JPEG", "WEBP"]:
            # Use EXIF UserComment (0x9286)
            exif = img.getexif()
            exif[0x9286] = prompt
            save_args["exif"] = exif
            if output_format == "WEBP":
                save_args["lossless"] = True

    buf = io.BytesIO()
    img.save(buf, format=output_format, **save_args)
    return buf.getvalue()

class ImageGenerator(ABC):
    """
    Abstract Base Class for all image generation backends.

    Implementing a new generator:
    1. Inherit from this class.
    2. Implement the `generate` method.
    3. (Optional) Initialize API keys/clients in `__init__`.
    4. Register the new class in the `get_generator` factory function.
    """

    @abstractmethod
    def generate(self, prompt: str, aspect_ratio: str = "2:3", image_size: str = "1K", ref_image_data: str | None = None, target_path: str | None = None) -> tuple[bool, bytes | None, str | None]:
        """
        Main execution method for generating an image.

        Args:
            prompt (str): The text description of the image to generate.
            aspect_ratio (str): Target aspect ratio (e.g., "1:1", "16:9", "2:3"). Defaults to "2:3".
            image_size (str): Target resolution/quality (e.g., "1K", "4K"). Defaults to "1K".
            ref_image_data (str | None): Base64 encoded string of a reference image for image-to-image/inpainting tasks.

        Returns:
            tuple[bool, bytes | None, str | None]:
                - bool: True if generation was successful, False otherwise.
                - bytes | None: The raw PNG bytes of the generated image (None on failure).
                - str | None: Error message if success is False (None on success).
        """
        pass

DEFAULT_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image-preview:generateContent"

class GoogleAINanoBananaGenerator(ImageGenerator):
    def __init__(self, api_key: str | None = None, api_url: str | None = None):
        self.api_key = api_key or os.getenv("API_KEY")
        self.api_url = api_url or os.getenv("GOOGLE_API_URL") or DEFAULT_API_URL
        self.headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json"
        }

    def generate(self, prompt: str, aspect_ratio: str = "2:3", image_size: str = "1K", ref_image_data: str | None = None, target_path: str | None = None) -> tuple[bool, bytes | None, str | None]:
        payload = {
            "contents": [{
                "parts": [
                    {"text": prompt}
                ]
            }],
            "generationConfig": {
                "responseModalities": ["IMAGE"],
                "imageConfig": {
                    "aspectRatio": aspect_ratio,
                    "imageSize": image_size
                }
            }
        }

        if ref_image_data:
            # Always use image/png for high quality generation regardless of input format.
            # Output type conversion (e.g. to JPEG/WebP) is the caller's responsibility.
            payload["contents"][0]["parts"].append(
                {"inline_data": {"mime_type": "image/png", "data": ref_image_data}}
            )

        try:
            response = requests.post(self.api_url, headers=self.headers, json=payload, timeout=180)
            if response.status_code != 200:
                return False, None, f"HTTP {response.status_code}: {response.text}"

            result = response.json()

            # Check for prompt blocking
            if "promptFeedback" in result and "blockReason" in result["promptFeedback"]:
                reason = result["promptFeedback"]["blockReason"]
                return False, None, f"Prompt Blocked: {reason}"

            if "candidates" not in result or not result["candidates"]:
                return False, None, "No candidates in response"

            candidate = result["candidates"][0]
            finish_reason = candidate.get("finishReason")

            if finish_reason and finish_reason != "STOP":
                safety_info = ""
                if "safetyRatings" in candidate:
                    triggered = [r["category"] for r in candidate["safetyRatings"] if r.get("probability") in ["MEDIUM", "HIGH"]]
                    if triggered:
                        safety_info = f" - Triggered: {', '.join(triggered)}"
                return False, None, f"Finish Reason: {finish_reason}{safety_info}"

            content = candidate.get("content")
            if not content or "parts" not in content or not content["parts"]:
                return False, None, f"Empty content, Reason: {finish_reason}"

            image_part = content["parts"][0]
            if "inlineData" not in image_part:
                return False, None, "No image data in response part"

            image_data_base64 = image_part["inlineData"]["data"]
            return True, base64.b64decode(image_data_base64), None

        except Exception as e:
            return False, None, f"{type(e).__name__}: {str(e)}"

class VertexAIBananaGenerator(ImageGenerator):
    def __init__(self, api_key: str | None = None, api_url: str | None = None):
        self.api_key = api_key or os.getenv("GOOGLE_CLOUD_API_KEY") or os.getenv("API_KEY")
        self.api_url = api_url
        self.model = os.getenv("VERTEX_MODEL", "gemini-3.1-flash-image-preview")
        self.client = genai.Client(
            vertexai=True,
            api_key=self.api_key,
        )

    def generate(self, prompt: str, aspect_ratio: str = "2:3", image_size: str = "1K", ref_image_data: str | None = None, target_path: str | None = None) -> tuple[bool, bytes | None, str | None]:
        try:
            parts = [types.Part(text=prompt)]
            if ref_image_data:
                parts.append(
                    types.Part(
                        inline_data=types.Blob(
                            mime_type="image/png",
                            data=base64.b64decode(ref_image_data),
                        )
                    )
                )

            response = self.client.models.generate_content(
                model=self.model,
                contents=[types.Content(role="user", parts=parts)],
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(
                        aspect_ratio=aspect_ratio,
                        image_size=image_size,
                        output_mime_type="image/png",
                    ),
                    safety_settings=[
                        types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="OFF"),
                        types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="OFF"),
                        types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="OFF"),
                        types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="OFF"),
                    ],
                ),
            )

            candidates = getattr(response, "candidates", None) or []
            if not candidates:
                return False, None, "No candidates in response"

            candidate = candidates[0]
            finish_reason = getattr(candidate, "finish_reason", None)
            if finish_reason and str(finish_reason).split(".")[-1] != "STOP":
                safety_info = ""
                ratings = getattr(candidate, "safety_ratings", None) or []
                triggered = [
                    str(getattr(r, "category", ""))
                    for r in ratings
                    if str(getattr(r, "probability", "")).split(".")[-1] in ["MEDIUM", "HIGH"]
                ]
                if triggered:
                    safety_info = f" - Triggered: {', '.join(triggered)}"
                return False, None, f"Finish Reason: {finish_reason}{safety_info}"

            content = getattr(candidate, "content", None)
            content_parts = getattr(content, "parts", None) or []
            if not content_parts:
                return False, None, f"Empty content, Reason: {finish_reason}"

            image_part = next((p for p in content_parts if getattr(p, "inline_data", None)), None)
            if not image_part:
                return False, None, "No image data in response parts"

            inline_data = image_part.inline_data
            image_data = getattr(inline_data, "data", None)
            if image_data is None:
                return False, None, "Image data is empty"

            if isinstance(image_data, str):
                image_bytes = base64.b64decode(image_data)
            else:
                image_bytes = bytes(image_data)

            return True, image_bytes, None

        except Exception as e:
            return False, None, f"{type(e).__name__}: {str(e)}"

class RunningHubNanoBananaGenerator(ImageGenerator):
    """
    Generator using RunningHub's OpenAPI v2.
    Specifically supports the Gemini 3.1 Flash (rhart-image-n-g31-flash-official) model.
    """
    def __init__(self, api_key: str | None = None, api_url: str | None = None):
        self.api_key = api_key or os.getenv("RUNNINGHUB_API_KEY")
        # Use the specific endpoint from the user's request
        # self.api_url = api_url or "https://www.runninghub.ai/openapi/v2/rhart-image-n-g31-flash-official/image-to-image"
        self.api_url = api_url or "https://www.runninghub.ai/openapi/v2/rhart-image-n-g31-flash/image-to-image"

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        self.db_path = "runninghub_tasks.db"
        self._init_db()

    def _init_db(self):
        """Initializes the SQLite database for tracking tasks."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    taskId TEXT PRIMARY KEY,
                    targetPath TEXT NOT NULL,
                    prompt TEXT,
                    aspectRatio TEXT,
                    resolution TEXT,
                    createdAt DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def _save_task(self, task_id: str, target_path: str, prompt: str, aspect_ratio: str, resolution: str):
        """Saves a task to the database."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO tasks (taskId, targetPath, prompt, aspectRatio, resolution) VALUES (?, ?, ?, ?, ?)",
                (task_id, target_path, prompt, aspect_ratio, resolution)
            )

    def _remove_task(self, task_id: str):
        """Removes a task from the database."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM tasks WHERE taskId = ?", (task_id,))

    def generate(self, prompt: str, aspect_ratio: str = "2:3", image_size: str = "1K", ref_image_data: str | None = None, target_path: str | None = None) -> tuple[bool, bytes | None, str | None]:
        image_urls = []
        if ref_image_data:
            success, result = self._upload_image(ref_image_data)
            if not success:
                return False, None, f"Image Upload Failed: {result}"
            image_urls = [result]

        # Use the structure from the documentation
        payload = {
            "imageUrls": image_urls,
            "prompt": prompt,
            "aspectRatio": aspect_ratio,
            "resolution": image_size.lower()  # "1k" instead of "1K"
        }

        try:
            # Step 1: Submit the task
            response = requests.post(self.api_url, headers=self.headers, json=payload, timeout=300)
            if response.status_code != 200:
                print(f"DEBUG: RunningHub Submit HTTP Error: {response.text}")
                return False, None, f"HTTP {response.status_code}: {response.text}"

            submit_result = response.json()
            task_id = submit_result.get("taskId")
            if not task_id:
                return False, None, f"No taskId returned: {submit_result}"

            # Save task to DB if target_path is provided
            if target_path:
                self._save_task(task_id, target_path, prompt, aspect_ratio, image_size.lower())

            # Step 2: Poll for completion
            import time
            query_url = "https://www.runninghub.ai/openapi/v2/query"
            max_retries = 60 # 5 minutes with 5s interval

            for i in range(max_retries):
                time.sleep(5)
                query_payload = {"taskId": task_id}
                query_resp = requests.post(query_url, headers=self.headers, json=query_payload, timeout=60)

                if query_resp.status_code != 200:
                    continue # Try again on transient errors

                result = query_resp.json()
                status = result.get("status")

                if status == "SUCCESS":
                    results = result.get("results", [])
                    if not results:
                        return False, None, "Task succeeded but no results returned"

                    image_url = results[0].get("url")
                    if not image_url:
                        return False, None, "No image URL in results"

                    # Download the result image
                    img_resp = requests.get(image_url, timeout=60)
                    if img_resp.status_code != 200:
                        return False, None, f"Failed to download result image: HTTP {img_resp.status_code}"

                    self._finish_task(task_id)
                    return True, img_resp.content, None

                elif status == "FAILED":
                    error_msg = result.get("errorMessage") or result.get("errorCode") or "Unknown failure"
                    failed_reason = result.get("failedReason")
                    if failed_reason and isinstance(failed_reason, (str, dict)) and failed_reason != {}:
                        error_msg += f" (Reason: {failed_reason})"
                    self._finish_task(task_id)
                    return False, None, f"Task Failed: {error_msg}"

                # If status is RUNNING or QUEUED, we continue polling

            return False, None, f"Polling timed out for taskId: {task_id}"

        except Exception as e:
            return False, None, f"{type(e).__name__}: {str(e)}"
        finally:
            if 'task_id' in locals() and task_id:
                # We only remove if it's NOT a timeout, but user wants to remove when finished.
                # If it's a timeout, we keep it in DB so fetch_tasks.py can find it.
                # However, the user said "when it is finished, remove it from db".
                # Polling timeout is not "finished" if we want to fetch it later.
                pass

    def _finish_task(self, task_id: str):
        """Helper to remove task after successful processing or explicit failure."""
        self._remove_task(task_id)

    def _upload_image(self, base64_data: str) -> tuple[bool, str]:
        """Uploads base64 image data to RunningHub and returns the URL."""
        # Endpoint from the provided documentation
        upload_url = "https://www.runninghub.cn/openapi/v2/media/upload/binary"
        try:
            image_bytes = base64.b64decode(base64_data)
            # Documentation says form-data with key 'file'
            files = {'file': ('input.png', image_bytes, 'image/png')}

            resp = requests.post(upload_url, headers={"Authorization": f"Bearer {self.api_key}"}, files=files, timeout=60)
            if resp.status_code != 200:
                print(f"DEBUG: RunningHub Upload HTTP Error: {resp.text}")
                return False, f"HTTP {resp.status_code}: {resp.text}"

            res = resp.json()
            if res.get("code") != 0:
                print(f"DEBUG: RunningHub Upload API Error: {res}")
                return False, f"API {res.get('code')}: {res.get('message', res.get('msg'))}"

            data = res.get("data", {})
            # Use download_url as primary, then construct view URL if needed
            url = data.get("download_url")
            if url:
                return True, url

            filename = data.get("fileName") or data.get("filename")
            if filename:
                # Fallback to the view URL format often seen in RunningHub
                return True, f"https://www.runninghub.cn/view?filename={filename}&type=input"

            return False, "No URL or filename in upload response"
        except Exception as e:
            return False, str(e)

def get_generator() -> ImageGenerator:
    """
    Factory function to get a generator based on the GENERATOR_TYPE environment variable.
    Defaults to VertexAIBananaGenerator.
    """
    gen_type = os.getenv("GENERATOR_TYPE", "VertexAI").lower()

    if gen_type == "googleai":
        return GoogleAINanoBananaGenerator()
    elif gen_type == "runninghub":
        return RunningHubNanoBananaGenerator()
    else:
        return VertexAIBananaGenerator()
