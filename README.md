# Banana Image Project

This project provides scripts for generating, expanding, and stylizing images with Gemini and Vertex AI.

## Installation

> [!IMPORTANT]
> Run all commands below from the project root directory.

1. **Set up a virtual environment:**
   Create and activate a new Python virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # macOS/Linux
   # Or on Windows: venv\Scripts\activate
   ```

2. **Install dependencies:**
   Install the required packages inside the **activated** virtual environment:
   ```bash
   pip install -r requirements.txt
   ```

## Configuration

Create a `.env` file in the project root to store API keys and application settings. You can use the provided example file as a starting point:

1. **Create the configuration file:**
   ```bash
   cp .env.example .env
   ```

2. **Edit the `.env` file:**
   Open `.env` in your preferred editor and fill in the required API keys.

### API key reference
- `API_KEY`: Required when using **Google AI** (Gemini API).
- `GOOGLE_CLOUD_API_KEY`: Required when using **Vertex AI**.
- `RUNNINGHUB_API_KEY`: Required when using the **RunningHub** backend.

### RunningHub referral
- RunningHub invite link: [https://www.runninghub.ai/?inviteCode=z7nlf2ud](https://www.runninghub.ai/?inviteCode=z7nlf2ud)
- Nano Banana pricing: $0.02 per 4K image generation.
- Low-price model link: [https://www.runninghub.ai/call-api/api-detail/2027196343409463297?inviteCode=z7nlf2ud](https://www.runninghub.ai/call-api/api-detail/2027196343409463297?inviteCode=z7nlf2ud)

### General settings
- `CONCURRENCY_LIMIT`: Number of generation tasks to run in parallel. Default: `1`.
- `IMAGE_PREFIX`: Prefix used for generated filenames. Default: `image`.
- `IMAGE_FORMAT`: Output image format such as `png`, `jpg`, or `webp`. Default: `png`.

### `generate.py` settings
- `IMAGE_SIZE`: Target image size, for example `1K`.
- `ASPECT_RATIO`: Target aspect ratio, for example `auto`.

### `gravure.py` settings
- `GRAVURE_IMAGE_SIZE`: Target image size for magazine covers. Default: `4K`.
- `GRAVURE_ASPECT_RATIO`: Target aspect ratio for magazine covers. Default: `2:3`.

### `expand.py` settings
- `EXPAND_IMAGE_SIZE`: Target size for expanded images. Default: `4K`.
- `EXPAND_ASPECT_RATIO`: Target aspect ratio for expanded images. Default: `9:20`.

## Usage

> [!IMPORTANT]
> `generate.py` uses a fixed reference image path: `inputs/input.png`.
> Put your source image at that exact path before running generation.

### Image generation (`generate.py`)
Generate images from the poses defined in a markdown file.

```bash
python generate.py <input_path> [--shuffle] [--total <number>]
```
- `<input_path>`: Path to a markdown file or directory containing pose lists.
- `--shuffle`: Randomize the pose order.
- `--total`: Limit the total number of images to generate.

**Examples:**
```bash
# Generate all poses defined in sitting.md
python generate.py poses/sitting.md

# Randomly select 5 poses from the poses directory
python generate.py poses --shuffle --total 5
```

### Magazine cover generation (`gravure.py`)
Convert existing images into Japanese magazine-style covers.

```bash
python gravure.py <input_path>
```
- `<input_path>`: Path to a single image or an image directory.

**Examples:**
```bash
# Process a single image
python gravure.py outputs/image-sitting-01.png

# Process an entire directory
python gravure.py outputs/
```

### Image expansion (`expand.py`)
Expand images to a target aspect ratio.

```bash
python expand.py <input_path>
```
- `<input_path>`: Path to a single image or an image directory.

**Example:**
```bash
# Expand the canvas of a single image
python expand.py outputs/image-sitting-01.png
```
