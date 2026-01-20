#!/bin/bash
set -e

CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$CURRENT_DIR"

echo "=========================================="
echo "Setting up Text Generator with Ollama"
echo "=========================================="
echo "Working directory: ${CURRENT_DIR}"
echo ""

OLLAMA_HOME="${CURRENT_DIR}/ollama"
OLLAMA_BIN_DIR="${OLLAMA_HOME}/bin"
OLLAMA_MODELS_DIR="${OLLAMA_HOME}/models"

echo "[1/6] Creating Ollama directory structure..."
mkdir -p "${OLLAMA_BIN_DIR}"
mkdir -p "${OLLAMA_MODELS_DIR}"
echo "   ✓ Created ${OLLAMA_HOME}"
echo "   ✓ Created ${OLLAMA_BIN_DIR}"
echo "   ✓ Created ${OLLAMA_MODELS_DIR}"

echo "[2/6] Downloading and installing Ollama..."
if [ -f "${OLLAMA_BIN_DIR}/ollama" ]; then
    echo "   Ollama binary already exists at ${OLLAMA_BIN_DIR}/ollama"
    echo "   Skipping download (remove ${OLLAMA_BIN_DIR}/ollama to re-download)"
else
    echo "   Downloading Ollama for Linux..."
    
    ARCH=$(uname -m)
    if [ "$ARCH" = "x86_64" ]; then
        OLLAMA_URL="https://ollama.com/download/ollama-linux-amd64"
    elif [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "arm64" ]; then
        OLLAMA_URL="https://ollama.com/download/ollama-linux-arm64"
    else
        echo "   ⚠️  Unsupported architecture: $ARCH"
        echo "   Attempting to download amd64 version..."
        OLLAMA_URL="https://ollama.com/download/ollama-linux-amd64"
    fi
    
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "${OLLAMA_URL}" -o "${OLLAMA_BIN_DIR}/ollama" || {
            echo "   ❌ Failed to download Ollama using curl"
            echo "   Trying alternative download method..."
            if command -v wget >/dev/null 2>&1; then
                wget -q "${OLLAMA_URL}" -O "${OLLAMA_BIN_DIR}/ollama" || {
                    echo "   ❌ Failed to download Ollama"
                    exit 1
                }
            else
                echo "   ❌ Neither curl nor wget found. Please install one of them."
                exit 1
            fi
        }
    elif command -v wget >/dev/null 2>&1; then
        wget -q "${OLLAMA_URL}" -O "${OLLAMA_BIN_DIR}/ollama" || {
            echo "   ❌ Failed to download Ollama"
            exit 1
        }
    else
        echo "   ❌ Neither curl nor wget found. Please install one of them."
        exit 1
    fi
    
    chmod +x "${OLLAMA_BIN_DIR}/ollama"
    echo "   ✓ Ollama downloaded and made executable"
fi

echo "[3/6] Verifying Ollama installation..."
if [ -f "${OLLAMA_BIN_DIR}/ollama" ]; then
    "${OLLAMA_BIN_DIR}/ollama" --version || {
        echo "   ⚠️  Ollama binary exists but version check failed"
        echo "   This may be normal if the binary needs to be run first"
    }
    echo "   ✓ Ollama binary is ready"
else
    echo "   ❌ Ollama binary not found at ${OLLAMA_BIN_DIR}/ollama"
    exit 1
fi

echo "[4/6] Creating Python virtual environment..."
if [ -d "${CURRENT_DIR}/venv" ]; then
    echo "   Virtual environment already exists at ${CURRENT_DIR}/venv"
    echo "   Skipping creation (remove directory to re-create)"
else
    if ! command -v python3 >/dev/null 2>&1; then
        echo "   ❌ Python 3 not found. Please install Python 3 first."
        exit 1
    fi
    python3 -m venv "${CURRENT_DIR}/venv"
    echo "   ✓ Created virtual environment at ${CURRENT_DIR}/venv"
fi

echo "   Activating virtual environment..."
source "${CURRENT_DIR}/venv/bin/activate"

echo "   Upgrading pip, setuptools, wheel..."
pip install --upgrade pip setuptools wheel --quiet

echo "[5/6] Installing Python dependencies..."
if [ -f "${CURRENT_DIR}/requirements.txt" ]; then
    pip install -q -r "${CURRENT_DIR}/requirements.txt"
    echo "   ✓ Installed dependencies from ${CURRENT_DIR}/requirements.txt"
else
    echo "   ⚠️  Warning: requirements.txt not found, installing basic dependencies..."
    pip install -q aiohttp requests
    echo "   ✓ Installed basic dependencies"
fi

echo "[6/6] Verifying installation..."
python3 -c "
import sys
import os
sys.path.insert(0, '${CURRENT_DIR}')
try:
    from services import text_generator
    print('   ✓ text_generator module: OK')
    if hasattr(text_generator, 'run_inference'):
        print('   ✓ run_inference function: OK')
    else:
        print('   ⚠️  run_inference function: NOT FOUND')
except Exception as e:
    print(f'   ⚠️  text_generator module: {e}')
" || {
    echo "   ⚠️  Verification had issues, but installation may still work"
}

echo ""
echo "=========================================="
echo "Setup completed successfully!"
echo "=========================================="
echo "Ollama home: ${OLLAMA_HOME}"
echo "Ollama binary: ${OLLAMA_BIN_DIR}/ollama"
echo "Models directory: ${OLLAMA_MODELS_DIR}"
echo "Virtual environment: ${CURRENT_DIR}/venv"
echo ""
echo "To use this setup, set the following environment variables:"
echo "  export OLLAMA_HOME=\"${OLLAMA_HOME}\""
echo "  export PATH=\"${OLLAMA_BIN_DIR}:\$PATH\""
echo ""
echo "Or run the start script which sets these automatically:"
echo "  bash ${CURRENT_DIR}/start-text-generator.sh"
echo ""
echo "To pull a model (e.g., llama3:8b):"
echo "  export OLLAMA_HOME=\"${OLLAMA_HOME}\""
echo "  export PATH=\"${OLLAMA_BIN_DIR}:\$PATH\""
echo "  ollama pull llama3:8b"
echo ""

