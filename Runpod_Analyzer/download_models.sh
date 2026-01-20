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

VENV_DIR="$SCRIPT_DIR/venv"
MODEL_CACHE_DIR="$SCRIPT_DIR/model_cache"
WHISPER_MODEL="${WHISPER_MODEL:-openai/whisper-small}"
MUSIC_MODEL_TYPE="${MUSIC_MODEL_TYPE:-musicnn}"

if [ ! -d "$VENV_DIR" ]; then
    echo "❌ Virtual environment not found. Run setup.sh first."
    exit 1
fi

source "$VENV_DIR/bin/activate"

echo "=========================================="
echo "Downloading Analyzer Models"
echo "=========================================="
echo "Whisper model: $WHISPER_MODEL"
echo "Music model: $MUSIC_MODEL_TYPE"
echo "Model cache: $MODEL_CACHE_DIR"
echo ""

mkdir -p "$MODEL_CACHE_DIR"

if [[ "$WHISPER_MODEL" == *"/"* ]]; then
    echo "[1/2] Downloading Whisper model from Hugging Face: $WHISPER_MODEL"
    python3 -c "
from huggingface_hub import snapshot_download
import os
model_dir = os.path.join('$MODEL_CACHE_DIR', 'whisper', '${WHISPER_MODEL//\//_}')
os.makedirs(model_dir, exist_ok=True)
print(f'Downloading to: {model_dir}')
snapshot_download(
    repo_id='$WHISPER_MODEL',
    local_dir=model_dir,
    local_dir_use_symlinks=False,
    token=os.getenv('HF_TOKEN')
)
print('✅ Whisper model downloaded successfully')
" || {
    echo "   ⚠️  Whisper model download failed"
    echo "   💡 Model will be downloaded on first use"
}
else
    echo "[1/2] Whisper model: $WHISPER_MODEL (will be downloaded on first use)"
fi

if [ "$MUSIC_MODEL_TYPE" = "mert" ]; then
    echo ""
    echo "[2/2] Downloading MERT-95M model..."
    MERT_MODEL_DIR="$MODEL_CACHE_DIR/MERT-v1-95M"
    if [ -d "$MERT_MODEL_DIR" ]; then
        echo "   ✅ MERT model already exists at $MERT_MODEL_DIR"
    else
        python3 -c "
from huggingface_hub import snapshot_download
import os
os.makedirs('$MERT_MODEL_DIR', exist_ok=True)
snapshot_download(
    repo_id='m-a-p/MERT-v1-95M',
    local_dir='$MERT_MODEL_DIR',
    local_dir_use_symlinks=False,
    token=os.getenv('HF_TOKEN')
)
print('✅ MERT-95M model downloaded successfully')
" || {
        echo "   ⚠️  MERT model download failed"
        echo "   💡 Model will be downloaded on first use"
    }
else
    echo "[2/2] Music model: $MUSIC_MODEL_TYPE (no download needed)"
fi

echo ""
echo "=========================================="
echo "Model download completed!"
echo "=========================================="























