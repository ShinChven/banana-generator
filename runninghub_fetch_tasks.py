import os
import requests
import sqlite3
import time
from dotenv import load_dotenv
from generators import convert_image_format

# Load environment variables
load_dotenv()

RUNNINGHUB_API_KEY = os.getenv("RUNNINGHUB_API_KEY")
DB_PATH = "runninghub_tasks.db"
QUERY_URL = "https://www.runninghub.ai/openapi/v2/query"
HEADERS = {
    "Authorization": f"Bearer {RUNNINGHUB_API_KEY}",
    "Content-Type": "application/json"
}

def fetch_unfetched_tasks():
    if not os.path.exists(DB_PATH):
        print("No task database found. Nothing to fetch.")
        return

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM tasks")
        tasks = cursor.fetchall()

    if not tasks:
        print("No unfetched tasks in database.")
        return

    print(f"Found {len(tasks)} unfetched tasks. Starting recovery...")

    for task in tasks:
        task_id = task['taskId']
        target_path = task['targetPath']
        prompt = task['prompt']

        print(f"Checking status for taskId: {task_id} (Target: {target_path})")

        try:
            query_payload = {"taskId": task_id}
            resp = requests.post(QUERY_URL, headers=HEADERS, json=query_payload, timeout=60)
            
            if resp.status_code != 200:
                print(f"  - Error querying task {task_id}: HTTP {resp.status_code}")
                continue

            result = resp.json()
            status = result.get("status")
            print(f"  - Current Status: {status}")

            if status == "SUCCESS":
                results = result.get("results", [])
                if not results:
                    print(f"  - Error: Success status but no results for {task_id}")
                    continue
                
                image_url = results[0].get("url")
                if not image_url:
                    print(f"  - Error: No image URL in results for {task_id}")
                    continue

                print(f"  - Downloading image...")
                img_resp = requests.get(image_url, timeout=60)
                if img_resp.status_code == 200:
                    # Determine target format from filename
                    ext = os.path.splitext(target_path)[1]
                    output_bytes = convert_image_format(img_resp.content, ext, prompt=prompt)
                    
                    os.makedirs(os.path.dirname(target_path), exist_ok=True)
                    with open(target_path, "wb") as f:
                        f.write(output_bytes)
                    
                    print(f"  - ✅ Success! Saved to {target_path}")
                    remove_task(task_id)
                else:
                    print(f"  - Error downloading image: HTTP {img_resp.status_code}")

            elif status == "FAILED":
                error_msg = result.get("errorMessage") or "Unknown failure"
                error_code = result.get("errorCode")
                if error_code:
                    error_msg = f"[{error_code}] {error_msg}"
                
                failed_reason = result.get("failedReason")
                if failed_reason and isinstance(failed_reason, (str, dict)) and failed_reason != {}:
                    error_msg += f" (Reason: {failed_reason})"
                    
                print(f"  - ❌ Task failed on RunningHub: {error_msg}")
                remove_task(task_id)
            
            elif status in ["RUNNING", "QUEUED"]:
                print(f"  - Task is still in progress. Try again later.")

        except Exception as e:
            print(f"  - Exception processing task {task_id}: {str(e)}")

def remove_task(task_id):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM tasks WHERE taskId = ?", (task_id,))
    print(f"  - Removed task {task_id} from database.")

if __name__ == "__main__":
    fetch_unfetched_tasks()
    print("Recovery process complete.")
