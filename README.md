# Clipizy Dependencies

This repository contains all dependencies and workers for the Clipizy project, including Audio Analyzer (Whisper), ComfyUI, and other services.

## Quick Start

After cloning this repository, run the main setup script:

```bash
./setup.sh
```

This will:
1. Check and install system dependencies
2. Set up Hugging Face CLI for model downloads
3. Run setup scripts for all workers (Analyzer, ComfyUI, etc.)
4. Download configured models from Hugging Face

## Prerequisites

- Linux (Ubuntu/Debian recommended)
- Python 3.10
- Git
- CUDA-capable GPU (optional, for GPU acceleration)

## Setup Process

### 1. Clone the Repository

```bash
git clone <your-repo-url>
cd Clipizy_Dependencies
```

### 2. Configure Environment Variables

Create a `.env` file in the root directory:

```bash
# Hugging Face Token (optional, for private models)
HF_TOKEN=your_huggingface_token_here

# Analyzer Configuration
WHISPER_MODEL=openai/whisper-small
MUSIC_MODEL_TYPE=musicnn

# API Configuration
API_PORT=8311
API_HOST=0.0.0.0
```

### 3. Run Main Setup

```bash
./setup.sh
```

The setup script will:
- Install system dependencies
- Set up Hugging Face CLI
- Create virtual environments for each worker
- Install Python dependencies
- Download models (if configured)

### 4. Configure Models

#### Analyzer Models

Models are configured via environment variables in `.env`:
- `WHISPER_MODEL`: Hugging Face model ID (e.g., `openai/whisper-small`)
- `MUSIC_MODEL_TYPE`: `musicnn` or `mert`

To download models manually:
```bash
cd Runpod_Analyzer
./download_models.sh
```

#### ComfyUI Models

Create or edit `Runpod_Comfyui/models.json`:

```json
{
  "checkpoints": [
    {
      "name": "model.safetensors",
      "hf_repo_id": "runwayml/stable-diffusion-v1-5",
      "hf_filename": "v1-5-pruned.safetensors"
    }
  ],
  "vae": [
    {
      "name": "vae.safetensors",
      "hf_repo_id": "stabilityai/sd-vae-ft-mse",
      "hf_filename": "vae-ft-mse-840000-ema-pruned.safetensors"
    }
  ],
  "loras": [],
  "controlnet": []
}
```

Then download:
```bash
cd Runpod_Comfyui
./download_models.sh
```

## Project Structure

```
Clipizy_Dependencies/
├── setup.sh                    # Main setup script
├── start.sh                    # Start all services
├── .env                        # Environment variables (not in git)
├── .gitignore                  # Git ignore rules
├── Runpod_Analyzer/            # Audio Analyzer worker
│   ├── setup.sh                # Analyzer setup
│   ├── download_models.sh      # Download Whisper models
│   └── model_cache/            # Model cache (not in git)
├── Runpod_Comfyui/             # ComfyUI worker
│   ├── setup.sh                # ComfyUI setup
│   ├── download_models.sh      # Download ComfyUI models
│   ├── models.json             # Model configuration
│   └── ComfyUI/                # ComfyUI installation
│       └── models/             # ComfyUI models (not in git)
└── Videomaker/                 # Video maker worker
```

## Hugging Face Setup

### Getting a Hugging Face Token

1. Go to https://huggingface.co/settings/tokens
2. Create a new token (read access is sufficient for public models)
3. Add it to your `.env` file as `HF_TOKEN=your_token_here`

### Login via CLI

The setup script will prompt you to login, or you can do it manually:

```bash
huggingface-cli login
```

## Starting Services

After setup, start all services:

```bash
./start.sh
```

This will start:
- Audio Analyzer (port 8311)
- ComfyUI workers (ports 8188, 8189)
- Video Maker orchestrator

## Individual Worker Setup

Each worker has its own setup script that can be run independently:

### Audio Analyzer

```bash
cd Runpod_Analyzer
./setup.sh
./download_models.sh
```

### ComfyUI

```bash
cd Runpod_Comfyui
./setup.sh
./download_models.sh
```

## Model Locations

- **Analyzer models**: `Runpod_Analyzer/model_cache/`
- **ComfyUI models**: `Runpod_Comfyui/ComfyUI/models/`
  - Checkpoints: `models/checkpoints/`
  - VAE: `models/vae/`
  - LoRAs: `models/loras/`
  - ControlNet: `models/controlnet/`

## Git Configuration

The repository is initialized with Git. Models and virtual environments are excluded via `.gitignore`.

To commit your changes:

```bash
git add .
git commit -m "Your commit message"
git remote add origin <your-repo-url>
git push -u origin main
```

## Troubleshooting

### Hugging Face Authentication Issues

If model downloads fail:
1. Check your `HF_TOKEN` in `.env`
2. Verify token has read access
3. Try logging in manually: `huggingface-cli login`

### Model Download Failures

Models will be downloaded on first use if the download script fails. Check:
- Internet connection
- Hugging Face token validity
- Model repository accessibility

### Python Version Issues

Ensure Python 3.10 is installed:
```bash
python3.10 --version
```

If not installed, the setup script will attempt to install it automatically.

## License

[Add your license information here]























