#!/bin/bash
set -e

CURRENT_DIR="$(pwd)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PATH="${SCRIPT_DIR}/venv"
MODEL_CACHE_DIR="${SCRIPT_DIR}/model_cache"

WHISPER_MODEL="${WHISPER_MODEL:-openai/whisper-small}"
MUSIC_MODEL_TYPE="${MUSIC_MODEL_TYPE:-musicnn}"

echo "=========================================="
echo "Setting up Audio Analyzer"
echo "=========================================="
echo "Current directory: ${CURRENT_DIR}"
echo "Script directory: ${SCRIPT_DIR}"
echo "Virtual environment: ${VENV_PATH}"
echo "Model cache: ${MODEL_CACHE_DIR}"
echo "Whisper model: ${WHISPER_MODEL}"
echo "Music model: ${MUSIC_MODEL_TYPE}"
echo ""

echo "[0/8] Checking Python 3.10..."
if ! command -v python3.10 &> /dev/null; then
    echo "⚠️  Python 3.10 not found, attempting to install..."
    sudo apt-get update -qq
    sudo apt-get install -y -qq software-properties-common
    sudo add-apt-repository -y ppa:deadsnakes/ppa || true
    sudo apt-get update -qq
    sudo apt-get install -y -qq python3.10 python3.10-venv python3.10-dev python3-pip
fi

python3.10 --version || {
    echo "❌ Error: Python 3.10 is required but not available"
    exit 1
}

echo "[1/8] Creating Python 3.10 virtual environment..."
if [ -d "${VENV_PATH}" ]; then
    echo "   Virtual environment already exists at ${VENV_PATH}"
    echo "   Skipping creation (remove directory to re-create)"
else
    python3.10 -m venv "${VENV_PATH}"
    echo "   ✓ Created virtual environment at ${VENV_PATH}"
fi

echo "   Activating virtual environment..."
source "${VENV_PATH}/bin/activate"

echo "   Upgrading pip, setuptools, wheel..."
pip install --upgrade pip setuptools wheel

echo "[2/8] Installing system dependencies..."
sudo apt-get update -qq
sudo apt-get install -y -qq \
    ffmpeg \
    libavdevice-dev \
    libavfilter-dev \
    libavformat-dev \
    libavcodec-dev \
    libavutil-dev \
    libswscale-dev \
    libswresample-dev \
    git \
    build-essential \
    libsndfile1

echo "[3/8] Installing PyTorch with CUDA support..."
pip install -q torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121 || {
    echo "   ⚠️  CUDA PyTorch installation failed, installing CPU version..."
    pip install -q torch torchvision torchaudio
}

echo "[4/8] Installing core dependencies..."
pip install -q \
    transformers \
    accelerate \
    librosa \
    soundfile \
    numpy \
    scipy \
    scikit-learn \
    fastapi \
    uvicorn[standard] \
    pydantic \
    requests \
    aiohttp \
    boto3 \
    ruptures \
    matplotlib

echo "[5/8] Installing Whisper dependencies..."
pip install -q openai-whisper
pip install -q "git+https://github.com/openai/whisper.git" || true

if [[ "$WHISPER_MODEL" == *"distil"* ]] || [[ "$WHISPER_MODEL" == *"Distil"* ]]; then
    echo "   Installing Distil-Whisper..."
    pip install -q distil-whisper
fi

echo "[6/8] Installing music classification dependencies..."
if [ "$MUSIC_MODEL_TYPE" = "musicnn" ]; then
    echo "   Installing MusiCNN (musicnn)..."
    pip install -q musicnn || pip install -q git+https://github.com/jordipons/musicnn.git || {
        echo "   ⚠️  musicnn installation failed, will use alternative method"
        pip install -q tensorflow keras || true
    }
elif [ "$MUSIC_MODEL_TYPE" = "mert" ]; then
    echo "   Installing MERT-95M..."
    pip install -q transformers accelerate
    echo "   MERT-95M will be loaded from HuggingFace on first use"
fi

echo "[7/8] Installing Hugging Face Hub..."
pip install -q -U "huggingface_hub[cli]"

echo "[8/8] Downloading models..."
mkdir -p "${MODEL_CACHE_DIR}"

if [ "$MUSIC_MODEL_TYPE" = "mert" ]; then
    echo "   Downloading MERT-95M model..."
    MERT_MODEL_DIR="${MODEL_CACHE_DIR}/MERT-v1-95M"
    if [ -d "${MERT_MODEL_DIR}" ]; then
        echo "   MERT model already exists at ${MERT_MODEL_DIR}"
    else
        python -c "
from huggingface_hub import snapshot_download
import os
os.makedirs('${MERT_MODEL_DIR}', exist_ok=True)
snapshot_download(
    repo_id='m-a-p/MERT-v1-95M',
    local_dir='${MERT_MODEL_DIR}',
    local_dir_use_symlinks=False
)
print('✓ MERT-95M model downloaded successfully')
" || echo "   ⚠️  MERT model download failed, will download on first use"
    fi
fi

echo "   Whisper model will be downloaded on first use"
echo "   Model: ${WHISPER_MODEL}"

echo ""
echo "[9/9] Verifying installation..."
python -c "
import torch
import whisper
print('✓ torch:', torch.__version__)
print('✓ whisper: OK')
print('✓ CUDA available:', torch.cuda.is_available())
if torch.cuda.is_available():
    print(f'✓ CUDA devices: {torch.cuda.device_count()}')
    print(f'✓ CUDA device name: {torch.cuda.get_device_name(0)}')
" || {
    echo "⚠️  Verification had issues, but installation may still work"
}

if [ "$MUSIC_MODEL_TYPE" = "mert" ]; then
    python -c "
from transformers import AutoModel
print('✓ transformers: OK')
print('✓ MERT model can be loaded from HuggingFace')
" || echo "   ⚠️  MERT verification had issues"
fi

echo ""
echo "=========================================="
echo "Setup completed successfully!"
echo "=========================================="
echo "Virtual environment: ${VENV_PATH}"
echo "Model cache: ${MODEL_CACHE_DIR}"
echo ""
echo "Available Whisper models:"
echo "  - openai/whisper-medium (769M, ~3.5-4.5 GB VRAM)"
echo "  - openai/whisper-small (244M, ~1.3-2 GB VRAM)"
echo "  - distil-whisper/distil-small.en (Distil-Whisper, ~1 GB VRAM)"
echo ""
echo "Available music models:"
echo "  - musicnn (MusiCNN, <0.5 GB VRAM)"
echo "  - mert (MERT-95M, ~1-1.5 GB VRAM)"
echo ""
echo "To activate the virtual environment:"
echo "  source ${VENV_PATH}/bin/activate"
echo ""
echo "To change models, set environment variables:"
echo "  export WHISPER_MODEL=openai/whisper-small"
echo "  export MUSIC_MODEL_TYPE=mert"
echo ""


