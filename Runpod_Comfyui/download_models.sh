#!/bin/bash

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
if [ -f "$ROOT_DIR/.env" ]; then
    set -a
    source "$ROOT_DIR/.env"
    set +a
fi

COMFYUI_DIR="$SCRIPT_DIR/ComfyUI"
MODELS_DIR="$COMFYUI_DIR/models"

if [ ! -d "$COMFYUI_DIR" ]; then
    echo "❌ ComfyUI directory not found. Run setup.sh first."
    exit 1
fi

if [ ! -d "$SCRIPT_DIR/venv" ]; then
    echo "❌ Virtual environment not found. Run setup.sh first."
    exit 1
fi

source "$SCRIPT_DIR/venv/bin/activate"

echo "=========================================="
echo "Downloading ComfyUI Models"
echo "=========================================="
echo "Models directory: $MODELS_DIR"
echo ""

mkdir -p "$MODELS_DIR/checkpoints"
mkdir -p "$MODELS_DIR/vae"
mkdir -p "$MODELS_DIR/loras"
mkdir -p "$MODELS_DIR/controlnet"
mkdir -p "$MODELS_DIR/embeddings"
mkdir -p "$MODELS_DIR/upscale_models"

if [ -f "$SCRIPT_DIR/models.json" ]; then
    echo "📋 Found models.json configuration"
    python3 -c "
import json
import os
from huggingface_hub import hf_hub_download, snapshot_download
from pathlib import Path

with open('$SCRIPT_DIR/models.json', 'r') as f:
    config = json.load(f)

hf_token = os.getenv('HF_TOKEN')

def download_model(model_config, target_dir):
    if 'hf_repo_id' in model_config:
        repo_id = model_config['hf_repo_id']
        filename = model_config.get('hf_filename', None)
        subfolder = model_config.get('hf_subfolder', None)
        
        target_path = os.path.join(target_dir, model_config['name'])
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        
        print(f'Downloading {repo_id} to {target_path}...')
        try:
            if filename:
                hf_hub_download(
                    repo_id=repo_id,
                    filename=filename,
                    local_dir=os.path.dirname(target_path),
                    local_dir_use_symlinks=False,
                    token=hf_token
                )
                if os.path.exists(os.path.join(os.path.dirname(target_path), filename)):
                    if os.path.dirname(target_path) != target_dir:
                        os.rename(
                            os.path.join(os.path.dirname(target_path), filename),
                            target_path
                        )
            else:
                snapshot_download(
                    repo_id=repo_id,
                    local_dir=os.path.dirname(target_path),
                    local_dir_use_symlinks=False,
                    token=hf_token
                )
            print(f'✅ Downloaded {model_config[\"name\"]}')
        except Exception as e:
            print(f'⚠️  Failed to download {model_config[\"name\"]}: {e}')

if 'checkpoints' in config:
    for checkpoint in config['checkpoints']:
        if 'hf_repo_id' in checkpoint:
            download_model(checkpoint, '$MODELS_DIR/checkpoints')

if 'vae' in config:
    for vae in config['vae']:
        if 'hf_repo_id' in vae:
            download_model(vae, '$MODELS_DIR/vae')

if 'loras' in config:
    for lora in config['loras']:
        if 'hf_repo_id' in lora:
            download_model(lora, '$MODELS_DIR/loras')

if 'controlnet' in config:
    for controlnet in config['controlnet']:
        if 'hf_repo_id' in controlnet:
            download_model(controlnet, '$MODELS_DIR/controlnet')

print('✅ Model download process completed')
" || {
    echo "   ⚠️  Error processing models.json"
}
else
    echo "ℹ️  No models.json found. Skipping model downloads."
    echo "   💡 Create models.json to configure model downloads"
    echo "   💡 Example structure:"
    echo "   {"
    echo "     \"checkpoints\": ["
    echo "       {"
    echo "         \"name\": \"model.safetensors\","
    echo "         \"hf_repo_id\": \"runwayml/stable-diffusion-v1-5\","
    echo "         \"hf_filename\": \"v1-5-pruned.safetensors\""
    echo "       }"
    echo "     ]"
    echo "   }"
fi

echo ""
echo "=========================================="
echo "ComfyUI model download completed!"
echo "=========================================="
echo ""
echo "📦 Model directories:"
echo "   - Checkpoints: $MODELS_DIR/checkpoints/"
echo "   - VAE: $MODELS_DIR/vae/"
echo "   - LoRAs: $MODELS_DIR/loras/"
echo "   - ControlNet: $MODELS_DIR/controlnet/"
echo ""























