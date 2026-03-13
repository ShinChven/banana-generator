import os
import glob
import argparse
import concurrent.futures
import base64
import io
from dotenv import load_dotenv
from generators import get_generator, convert_image_format

# Load environment variables
load_dotenv()

# Configuration
GRAVURE_IMAGE_SIZE = os.getenv("GRAVURE_IMAGE_SIZE", "4K")
GRAVURE_ASPECT_RATIO = os.getenv("GRAVURE_ASPECT_RATIO", "2:3")
CONCURRENCY_LIMIT = int(os.getenv("CONCURRENCY_LIMIT", "1"))

# Prompt for generating magazine cover
try:
    with open("instructions/j-cover.md", "r") as f:
        GRAVURE_PROMPT = f.read().strip()
except FileNotFoundError:
    GRAVURE_PROMPT = "Turn this image into a Japanese magazine cover."

def encode_image(image_path):
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def process_image(image_path, generator, task_index, total_tasks):
    directory, filename = os.path.split(image_path)
    name, ext = os.path.splitext(filename)
    
    # Generate output filename
    output_filename = f"{name}-j-cover{ext}"
        
    output_path = os.path.join(directory, output_filename)
    
    prefix = f"[{task_index}/{total_tasks}]"
    
    print(f"{prefix} Generating cover: {filename} -> {output_filename}")
    
    try:
        ref_image_data = encode_image(image_path)
        
        success, image_bytes, error_msg = generator.generate(
            GRAVURE_PROMPT, 
            aspect_ratio=GRAVURE_ASPECT_RATIO, 
            image_size=GRAVURE_IMAGE_SIZE, 
            ref_image_data=ref_image_data,
            target_path=os.path.abspath(output_path)
        )
        
        if success and image_bytes:
            output_bytes = convert_image_format(image_bytes, ext, prompt=GRAVURE_PROMPT)
            with open(output_path, "wb") as f:
                f.write(output_bytes)
            return True, f"{prefix} ✅ Success: {output_filename}"
        else:
            print(f"{prefix} ❌ Error: {error_msg}")
            return False, f"{prefix} ❌ Error on {filename}: {error_msg}"
    except Exception as e:
        error_type = type(e).__name__
        print(f"{prefix} ❌ Exception ({error_type}): {str(e)}")
        return False, f"{prefix} ❌ Exception on {filename}: {error_type} - {str(e)}"

def main():
    parser = argparse.ArgumentParser(description="Generate Japanese magazine covers from images.")
    parser.add_argument("input_path", help="Path to a single image file or a folder containing images.")
    args = parser.parse_args()
    
    input_path = args.input_path
    image_files = []
    
    if os.path.isfile(input_path):
        image_files.append(input_path)
    elif os.path.isdir(input_path):
        # Supported image extensions
        extensions = ["*.png", "*.jpg", "*.jpeg", "*.webp"]
        for ext in extensions:
            image_files.extend(glob.glob(os.path.join(input_path, ext)))
            image_files.extend(glob.glob(os.path.join(input_path, ext.upper())))
            
        # Deduplicate
        image_files = list(set(image_files))
    else:
        print(f"Error: {input_path} is not a valid file or directory.")
        exit(1)
        
    if not image_files:
        print(f"No images found in {input_path}")
        exit(0)
        
    # Filter out already processed images
    tasks = []
    for img_path in image_files:
        filename = os.path.basename(img_path)
        # Skip if it's already a j-cover image
        if "-j-cover" in filename:
            continue
        # Skip expanded images
        if "-expanded-" in filename:
            continue
            
        name, ext = os.path.splitext(filename)
        
        output_filename = f"{name}-j-cover{ext}"
        output_path = os.path.join(os.path.dirname(img_path), output_filename)
        if os.path.exists(output_path):
            print(f"Skipping {filename}, target {output_filename} already exists.")
            continue
        tasks.append((img_path, None))
                
    total_tasks = len(tasks)
    if total_tasks == 0:
        print("No new images to process.")
        exit(0)
        
    print(f"Found {total_tasks} gravure tasks.")
    print(f"Aspect Ratio: {GRAVURE_ASPECT_RATIO}")
    print(f"Image Size: {GRAVURE_IMAGE_SIZE}")
    
    # Restrict concurrency to 1 for single files
    effective_concurrency = 1 if os.path.isfile(input_path) else CONCURRENCY_LIMIT
    if os.getenv("GENERATOR_TYPE", "").lower() == "runninghub":
        effective_concurrency = total_tasks
        print(f"RunningHub detected: Bypassing concurrency limit. Submitting {total_tasks} tasks at once.")
    
    print(f"Concurrency Limit: {effective_concurrency}")
    
    generator = get_generator()
    
    success_count = 0
    fail_count = 0
    
    print("\nStarting batch processing...")
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=effective_concurrency) as executor:
        futures = []
        for i, (img_path, _) in enumerate(tasks, start=1):
            futures.append(executor.submit(process_image, img_path, generator, i, total_tasks))
            
        for future in concurrent.futures.as_completed(futures):
            success, msg = future.result()
            print(msg)
            if success:
                success_count += 1
            else:
                fail_count += 1
                
    print(f"\nBatch processing complete.")
    print(f"Successfully generated: {success_count}/{total_tasks}")
    if fail_count > 0:
        print(f"Failed to generate: {fail_count}/{total_tasks}")

if __name__ == "__main__":
    main()
