#!/bin/bash

set -e
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=========================================="
echo "Clipizy Dependencies - Main Setup"
echo "=========================================="
echo ""

if [ -f "$SCRIPT_DIR/.env" ]; then
    echo "📋 Loading environment variables from .env"
    set -a
    source "$SCRIPT_DIR/.env"
    set +a
    echo "✅ Environment variables loaded"
    echo ""
fi

echo "[1/6] Checking system dependencies..."
if ! command -v git &> /dev/null; then
    echo "   Installing git..."
    sudo apt-get update -qq
    sudo apt-get install -y -qq git
fi

if ! command -v python3.10 &> /dev/null; then
    echo "   Installing Python 3.10..."
    sudo apt-get update -qq
    sudo apt-get install -y -qq software-properties-common
    sudo add-apt-repository -y ppa:deadsnakes/ppa || true
    sudo apt-get update -qq
    sudo apt-get install -y -qq python3.10 python3.10-venv python3.10-dev python3-pip
fi

echo "[2/6] Setting up Hugging Face CLI..."
if ! command -v huggingface-cli &> /dev/null; then
    echo "   Installing Hugging Face Hub CLI..."
    pip3 install --upgrade -q "huggingface_hub[cli]"
fi

if [ -z "$HF_TOKEN" ]; then
    echo "   ⚠️  HF_TOKEN not set in environment"
    echo "   💡 To download private models, set HF_TOKEN in .env file"
    echo "   💡 You can get your token from: https://huggingface.co/settings/tokens"
    echo ""
    read -p "   Do you want to login to Hugging Face now? (y/n): " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        huggingface-cli login
    fi
else
    echo "   ✅ HF_TOKEN found in environment"
    huggingface-cli login --token "$HF_TOKEN" || {
        echo "   ⚠️  HF_TOKEN login failed, continuing anyway..."
    }
fi

echo ""
echo "[3/6] Setting up Audio Analyzer (Whisper)..."
ANALYZER_DIR="$SCRIPT_DIR/Runpod_Analyzer"
if [ -d "$ANALYZER_DIR" ] && [ -f "$ANALYZER_DIR/setup.sh" ]; then
    echo "   Running Analyzer setup..."
    cd "$ANALYZER_DIR"
    bash setup.sh
    cd "$SCRIPT_DIR"
    echo "   ✅ Analyzer setup completed"
else
    echo "   ⚠️  Analyzer directory or setup.sh not found"
fi

echo ""
echo "[4/6] Setting up ComfyUI..."
COMFYUI_DIR="$SCRIPT_DIR/Runpod_Comfyui"
if [ -d "$COMFYUI_DIR" ] && [ -f "$COMFYUI_DIR/setup.sh" ]; then
    echo "   Running ComfyUI setup..."
    cd "$COMFYUI_DIR"
    bash setup.sh
    cd "$SCRIPT_DIR"
    echo "   ✅ ComfyUI setup completed"
else
    echo "   ⚠️  ComfyUI directory or setup.sh not found"
fi

echo ""
echo "[5/6] Setting up Ollama..."
OLLAMA_DIR="$SCRIPT_DIR/Runpod_Ollama"
if [ -d "$OLLAMA_DIR" ] && [ -f "$OLLAMA_DIR/build.sh.sh" ]; then
    echo "   Running Ollama setup..."
    cd "$OLLAMA_DIR"
    bash build.sh.sh
    cd "$SCRIPT_DIR"
    echo "   ✅ Ollama setup completed"
else
    echo "   ⚠️  Ollama directory or build.sh.sh not found"
fi

echo ""
echo "[6/6] Downloading models..."
echo "   Downloading Whisper models (if configured)..."
if [ -d "$ANALYZER_DIR" ] && [ -f "$ANALYZER_DIR/download_models.sh" ]; then
    cd "$ANALYZER_DIR"
    bash download_models.sh
    cd "$SCRIPT_DIR"
fi

echo "   Downloading ComfyUI models (if configured)..."
if [ -d "$COMFYUI_DIR" ] && [ -f "$COMFYUI_DIR/download_models.sh" ]; then
    cd "$COMFYUI_DIR"
    bash download_models.sh
    cd "$SCRIPT_DIR"
fi

echo "   Downloading Ollama models (if configured)..."
if [ -d "$OLLAMA_DIR" ] && [ -f "$OLLAMA_DIR/ollama/bin/ollama" ]; then
    export OLLAMA_HOME="$OLLAMA_DIR/ollama"
    export PATH="$OLLAMA_DIR/ollama/bin:$PATH"
    if [ -n "$OLLAMA_MODEL" ]; then
        echo "   Pulling Ollama model: $OLLAMA_MODEL"
        ollama pull "$OLLAMA_MODEL" || echo "   ⚠️  Failed to pull model $OLLAMA_MODEL"
    else
        echo "   💡 Set OLLAMA_MODEL in .env to automatically download models"
    fi
fi

echo ""
echo "=========================================="
echo "Setup completed successfully!"
echo "=========================================="
echo ""
echo "📋 Next steps:"
echo "   1. Review and configure .env file if needed"
echo "   2. Run './start.sh' to start all services"
echo ""
echo "📦 Model locations:"
echo "   - Analyzer models: $ANALYZER_DIR/model_cache/"
echo "   - ComfyUI models: $COMFYUI_DIR/ComfyUI/models/"
if [ -d "$OLLAMA_DIR" ]; then
    echo "   - Ollama models: $OLLAMA_DIR/ollama/models/"
fi
echo ""


