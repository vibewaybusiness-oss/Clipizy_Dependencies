#!/bin/bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d "ComfyUI" ]; then
    echo "Cloning ComfyUI..."
    git clone https://github.com/comfyanonymous/ComfyUI || true
fi

if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment..."
    python3.10 -m venv venv || true
fi

echo "Activating virtual environment..."
source venv/bin/activate || true

echo "Upgrading pip, setuptools, and wheel..."
pip install --upgrade pip setuptools wheel || true

pip install --no-cache-dir --force-reinstall torch==2.4.1 torchvision==0.19.1 torchaudio==2.4.1 || true
echo "Installing torch, torchvision, and torchaudio together (required for compatibility)..."
echo "Installing root requirements.txt..."

echo "Installing ninja..."
pip install ninja || true

echo "Installing main project dependencies..."
cd ComfyUI
pip install -r requirements.txt --ignore-installed || true
cd ..

if [ -f "requirements.txt" ]; then
    echo "Installing root requirements.txt..."
    echo "Installing torch, torchvision, and torchaudio together (required for compatibility)..."
    pip install --no-cache-dir --force-reinstall torch==2.4.1 torchvision==0.19.1 torchaudio==2.4.1 || true
    python3 -c "import torch; print(f'Torch version: {torch.__version__}')" || echo "Warning: torch may not be installed correctly"
    python3 -c "import torchvision; print(f'Torchvision version: {torchvision.__version__}')" || echo "Warning: torchvision may not be installed correctly"
    python3 -c "import torchaudio; print(f'Torchaudio version: {torchaudio.__version__}')" || echo "Warning: torchaudio may not be installed correctly"
    echo "Creating temporary requirements without flash-attn and torch packages..."
    grep -v "^flash-attn==" requirements.txt | grep -v "^flash-attention==" | grep -v "^torch==" | grep -v "^torchvision==" | grep -v "^torchaudio==" > /tmp/requirements_no_flash.txt || cp requirements.txt /tmp/requirements_no_flash.txt
    echo "Installing requirements (excluding flash-attn and torch packages)..."
    pip install -r /tmp/requirements_no_flash.txt || true
    rm -f /tmp/requirements_no_flash.txt
    echo "Installing flash-attn (requires torch in build environment, using --no-build-isolation)..."
    MAX_JOBS=4 pip install --no-build-isolation flash-attn==2.7.0.post2 || \
    pip install --no-build-isolation flash-attn==2.7.0.post2 || \
    pip install --no-build-isolation flash-attention==1.0.0 || \
    echo "Flash attention installation skipped" || true
fi

echo "Installing additional dependencies..."
pip install websocket-client || true

echo "Setting up custom nodes directory..."
mkdir -p ComfyUI/custom_nodes
cd ComfyUI/custom_nodes

if [ ! -d "ComfyUI-Manager" ]; then
    echo "Installing ComfyUI-Manager..."
    git clone https://github.com/Comfy-Org/ComfyUI-Manager || true
    cd ComfyUI-Manager
    pip install -r requirements.txt || true
    cd ..
fi

if [ ! -d "ComfyUI-TeaCache" ]; then
    echo "Installing TeaCache..."
    git clone https://github.com/welltop-cn/ComfyUI-TeaCache || true
    cd ComfyUI-TeaCache
    if [ -f "requirements.txt" ]; then
        pip install -r requirements.txt || true
    fi
    SETUPTOOLS_ENABLE_FEATURES="legacy-editable" pip install --no-build-isolation . 2>/dev/null || \
    pip install --no-build-isolation --no-deps . 2>/dev/null || \
    echo "TeaCache package installation skipped (will work from directory)" || true
    cd ..
fi

cd "$SCRIPT_DIR/ComfyUI"
if [ ! -d "SageAttention" ]; then
    git clone https://github.com/thu-ml/SageAttention.git
fi

if [ -d "SageAttention" ]; then
    cd SageAttention 
    export EXT_PARALLEL=4 NVCC_APPEND_FLAGS="--threads 8" MAX_JOBS=32
    pip install -e . --no-build-isolation || true
    cd ..
fi

if [ ! -d "SpargeAttn" ]; then
    git clone https://github.com/woct0rdho/SpargeAttn.git
fi

if [ -d "SpargeAttn" ]; then
    cd SpargeAttn 
    export EXT_PARALLEL=4 NVCC_APPEND_FLAGS="--threads 8" MAX_JOBS=32
    pip install -e . --no-build-isolation || true
    cd ..
fi

cd "$SCRIPT_DIR"

echo "Installing requirements for all custom nodes..."
CUSTOM_NODES_DIR="$SCRIPT_DIR/ComfyUI/custom_nodes"
if [ -d "$CUSTOM_NODES_DIR" ]; then
    cd "$CUSTOM_NODES_DIR"
    for node_dir in */; do
        if [ -d "$node_dir" ] && [ "$node_dir" != "__pycache__/" ]; then
            node_name=$(basename "$node_dir")
            echo "  Checking $node_name..."
            
            cd "$node_dir"
            
            if [ -f "requirements.txt" ]; then
                echo "    Installing requirements.txt for $node_name..."
                pip install -q -r requirements.txt 2>/dev/null || pip install -r requirements.txt || echo "    ⚠️  Failed to install requirements for $node_name"
            fi
            
            if [ -f "pyproject.toml" ] || [ -f "setup.py" ]; then
                echo "    Installing package for $node_name..."
                SETUPTOOLS_ENABLE_FEATURES="legacy-editable" pip install --no-build-isolation . 2>/dev/null || \
                pip install --no-build-isolation . 2>/dev/null || \
                pip install --no-build-isolation --no-deps . 2>/dev/null || \
                echo "    ⚠️  Package installation skipped for $node_name (will work from directory)"
            fi
            
            cd ..
        fi
    done
    cd "$SCRIPT_DIR"
fi

echo "Creating comfyui_workflow_templates directory..."
mkdir -p venv/lib/python3.10/site-packages/comfyui_workflow_templates/templates

echo "Creating jobs directory..."
mkdir -p jobs

echo "Setup complete!"

