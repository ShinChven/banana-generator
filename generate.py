import os
import glob
import re
import io
import argparse
import concurrent.futures
import base64
import random
import uuid
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from dotenv import load_dotenv
from generators import get_generator, convert_image_format

# Load environment variables
load_dotenv()

# Configuration
IMAGE_PREFIX = os.getenv("IMAGE_PREFIX", "image")
IMAGE_FORMAT = os.getenv("IMAGE_FORMAT", "png").lower()
IMAGE_SIZE = os.getenv("IMAGE_SIZE", "1K")
ASPECT_RATIO = os.getenv("ASPECT_RATIO", "auto")
CONCURRENCY_LIMIT = int(os.getenv("CONCURRENCY_LIMIT", "1"))
OUTPUT_DIR = "outputs"

# Initialize generator
generator = get_generator()

# Read and encode reference image
def encode_image(image_path):
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

# Reference image
ref_image_path = "inputs/input.png"
ref_image_data = encode_image(ref_image_path) if os.path.exists(ref_image_path) else None

# Load prompt and instruction from files
with open("instructions/generate.md", "r") as f:
    instruction_text = f.read()

def load_poses(file_path):
    if not os.path.exists(file_path):
        return []
    with open(file_path, "r") as f:
        lines = f.readlines()

    poses = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("- "):
            pose = stripped[2:].strip()
            if pose:
                poses.append(pose)
    return poses



def generate_image(index, total, pose_text, category):
    # Build request payload
    full_prompt = f"{instruction_text}\n\n## Specific Pose\n{pose_text}"

    print(f"[{index}/{total}] Testing pose: {pose_text[:50]}...")

    # Sanitize pose name for filename (first 30 chars)
    pose_name = re.sub(r'[^\w\s-]', '', pose_text.split(':')[0]).strip().replace(' ', '_')
    short_uuid = uuid.uuid4().hex[:8]
    output_filename = os.path.join(OUTPUT_DIR, f"{IMAGE_PREFIX}-{category}-{pose_name}-{short_uuid}.{IMAGE_FORMAT}")

    success, image_bytes, error_msg = generator.generate(
        full_prompt, 
        aspect_ratio=ASPECT_RATIO, 
        image_size=IMAGE_SIZE, 
        ref_image_data=ref_image_data,
        target_path=os.path.abspath(output_filename)
    )

    if not success:
        print(f"[{index}/{total}] Error: {error_msg}")
        return False, f"{pose_text} ({error_msg})"

    try:
        output_bytes = convert_image_format(image_bytes, f".{IMAGE_FORMAT}", prompt=full_prompt)
        with open(output_filename, "wb") as f:
            f.write(output_bytes)
        print(f"[{index}/{total}] ✅ Image saved: {output_filename}")
        return True, pose_text
    except Exception as e:
        error_type = type(e).__name__
        print(f"[{index}/{total}] Save Exception ({error_type}): {str(e)}")
        return False, f"{pose_text} (Save Exception: {error_type} - {str(e)})"

# Main execution
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate images using Gemini API.")
    parser.add_argument("input", help="Path to the poses markdown file or a directory containing markdown files.")
    parser.add_argument("--shuffle", action="store_true", help="Shuffle the order of poses.")
    parser.add_argument("--total", type=int, default=None, help="Limit the total number of images to generate.")
    args = parser.parse_args()

    input_path = args.input
    if os.path.isdir(input_path):
        input_files = sorted(glob.glob(os.path.join(input_path, "*.md")))
    else:
        input_files = [input_path]

    if not input_files:
        print(f"No markdown files found at {input_path}")
        exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    total_failed_poses = []

    all_tasks = []
    seen_poses = set()
    for file_path in input_files:
        category = os.path.splitext(os.path.basename(file_path))[0]
        # Skip failed.md and instruction.md if they are in the input directory
        if category in ["failed", "instruction"] and os.path.isdir(input_path):
            continue

        poses = load_poses(file_path)
        if not poses:
            continue

        for pose in poses:
            # Avoid processing the same pose text multiple times in one run
            if pose in seen_poses:
                continue
            seen_poses.add(pose)

            # Add task per pose
            all_tasks.append((category, pose))

    if args.shuffle:
        random.shuffle(all_tasks)

    if args.total is not None:
        all_tasks = all_tasks[:args.total]

    total_tasks = len(all_tasks)
    if total_tasks == 0:
        print(f"No poses found in {input_path}")
        exit(0)

    print(f"Loaded {total_tasks} tasks across {len(input_files)} file(s).")
    print(f"Starting processing with concurrency limit {CONCURRENCY_LIMIT}...")

    effective_concurrency = CONCURRENCY_LIMIT
    if os.getenv("GENERATOR_TYPE", "").lower() == "runninghub":
        effective_concurrency = total_tasks
        print(f"RunningHub detected: Bypassing concurrency limit. Submitting {total_tasks} tasks at once.")

    with concurrent.futures.ThreadPoolExecutor(max_workers=effective_concurrency) as executor:
        futures = []
        for i, (category, pose_text) in enumerate(all_tasks, start=1):
            futures.append(executor.submit(generate_image, i, total_tasks, pose_text, category))

        for future in concurrent.futures.as_completed(futures):
            success, pose_text = future.result()
            if not success:
                total_failed_poses.append(pose_text)

    if total_failed_poses:
        print(f"\n{len(total_failed_poses)} poses failed in total. Writing to failed.md...")
        with open("failed.md", "a") as f:
            for pose in total_failed_poses:
                f.write(f"- {pose}\n")
    else:
        print("\nAll poses processed successfully!")

    print("Batch processing complete.")
