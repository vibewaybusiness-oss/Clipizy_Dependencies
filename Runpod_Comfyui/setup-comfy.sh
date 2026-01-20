#!/bin/bash

# --- Configuration ---
# VENV_DIR: The name of the virtual environment directory (matches the tutorial)
VENV_DIR="venv"
# COMFYUI_DIR: The name of the ComfyUI installation directory (matches the tutorial's 'CU' concept)
COMFYUI_DIR="ComfyUI"
# PYTORCH_INDEX: Use the cu121 index, as cu128 is not a standard PyTorch index.
# PyTorch 2.3+ is compatible with CUDA 12.1/12.2 which should cover most setups.
PYTORCH_INDEX="https://download.pytorch.org/whl/cu121"
# SAGE_WHL_URL_WIN: URL for the Sage Attention 2.2 wheel file (Windows)
SAGE_WHL_URL_WIN="https://github.com/woct0rdho/SageAttention/releases/download/v2.2.0-windows/sageattention-2.2.0+cu128torch2.8.0-cp312-cp312-win_amd64.whl"
# SAGE_WHL_URL_LINUX: URL for the Sage Attention 2.1.1 wheel file (Linux) from Hugging Face
SAGE_WHL_URL_LINUX="https://huggingface.co/Kijai/PrecompiledWheels/resolve/refs%2Fpr%2F2/sageattention-2.1.1-cp312-cp312-linux_x86_64.whl"

# --- Utility Functions ---
check_error() {
    if [ $? -ne 0 ]; then
        echo "❌ ERROR: $1 failed. Exiting."
        exit 1
    fi
}

echo "Starting ComfyUI Installation on Linux (WSL) with Venv..."

# 1. Install System Prerequisites (Git, Python Venv, ffmpeg)
echo "## 1. Installing System Prerequisites (git, python3-venv, ffmpeg)..."
# Assuming Debian/Ubuntu-based WSL environment
sudo apt update
sudo apt install -y git python3-venv ffmpeg
check_error "apt installation"

# 2. Create and Activate Virtual Environment (Venv)
echo "## 2. Creating Python Virtual Environment: $VENV_DIR"
if [ -d "$VENV_DIR" ]; then
    echo "Virtual environment already exists, skipping creation."
else
    python3.12 -m venv $VENV_DIR
    check_error "Venv creation"
fi

echo "## 3. Activating Venv and configuring shell..."
source "$VENV_DIR/bin/activate"
check_error "Venv activation"

# Check if Venv is active
if [[ "$VIRTUAL_ENV" == *"$VENV_DIR"* ]]; then
    echo "✅ Venv activated successfully."
else
    echo "❌ Venv activation failed. Exiting."
    exit 1
fi

# 4. Clone ComfyUI Git Repo
echo "## 4. Cloning ComfyUI repository into $COMFYUI_DIR..."
if [ -d "$COMFYUI_DIR" ]; then
    echo "ComfyUI directory already exists, skipping clone."
    echo "If you want a fresh install, delete the directory and run this script again."
else
    git clone https://github.com/comfyanonymous/ComfyUI.git "$COMFYUI_DIR"
    check_error "ComfyUI git clone"
fi

cd "$COMFYUI_DIR"
check_error "Changing directory to $COMFYUI_DIR"

# 5. Install Requirements
echo "## 5. Installing ComfyUI core requirements (in Venv)..."
echo "Upgrading pip, setuptools, and wheel first..."
pip install --upgrade pip setuptools wheel

echo "Installing requirements (with fallback for problematic packages)..."
if ! pip install -r requirements.txt 2>&1 | tee /tmp/pip_install.log; then
    echo "⚠️  Some packages failed to install. Attempting fallback installation..."
    TEMP_REQ=$(mktemp)
    grep -v "^comfyui-frontend-package==" requirements.txt > "$TEMP_REQ" || cp requirements.txt "$TEMP_REQ"
    if pip install -r "$TEMP_REQ"; then
        echo "✅ Core requirements installed successfully (excluding frontend package)."
    else
        echo "⚠️  Some core requirements failed to install, but continuing..."
    fi
    rm -f "$TEMP_REQ"
    
    echo "Attempting to install comfyui-frontend-package separately (may fail)..."
    pip install comfyui-frontend-package || pip install "comfyui-frontend-package>=1.0" || {
        echo "⚠️  comfyui-frontend-package installation failed. This is often optional and ComfyUI may work without it."
        echo "You can try installing it manually later if needed."
    }
else
    echo "✅ All requirements installed successfully."
fi

# 6. Install PyTorch with CUDA support (cu121 used as standard index)
echo "## 6. Installing cu121 PyTorch (in Venv) - Index: $PYTORCH_INDEX"
pip install torch torchvision torchaudio --index-url $PYTORCH_INDEX
check_error "PyTorch installation"

# Note: The original instructions uninstall and reinstall torch. This is unnecessary on Linux
# and will be skipped to save time and potential issues.

# 7. Install Triton (Platform-specific installation)
echo "## 7. Installing Triton (in Venv)..."
if python -c "import triton" 2>/dev/null; then
    echo "Triton is already installed, skipping installation."
else
    if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" || "$OSTYPE" == "cygwin" ]]; then
        echo "Detected Windows environment, installing triton-windows..."
        pip install -U triton-windows || {
            echo "⚠️  triton-windows installation failed, trying standard triton..."
            pip install -U triton || echo "⚠️  Triton installation failed, but continuing..."
        }
    else
        echo "Detected Linux/WSL environment, installing standard triton package..."
        pip install -U triton || {
            echo "⚠️  Triton installation failed. This is often optional and ComfyUI may work without it."
            echo "You can try installing it manually later if needed."
        }
    fi
fi

# 8. Install Sage Attention
echo "## 8. Installing Sage Attention..."
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" || "$OSTYPE" == "cygwin" ]]; then
    echo "Detected Windows environment, downloading Windows wheel file..."
    wget -O sageattention.whl "$SAGE_WHL_URL_WIN" || {
        echo "⚠️  Sage Attention download failed, but continuing..."
    }
    if [ -f "sageattention.whl" ]; then
        echo "Installing Sage Attention 2.2 (in Venv)..."
        pip install ./sageattention.whl || {
            echo "⚠️  Sage Attention installation failed, but continuing..."
        }
        rm -f sageattention.whl
    fi
else
    echo "Detected Linux/WSL environment, downloading Linux wheel file..."
    PYTHON_VERSION=$(python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
    echo "Current Python version: $PYTHON_VERSION"
    
    if [ -f "sageattention.whl" ]; then
        echo "Removing existing wheel file..."
        rm -f sageattention.whl
    fi
    
    if [ "$PYTHON_VERSION" != "3.12" ]; then
        echo "⚠️  Warning: The available Linux wheel (sageattention-2.1.1) requires Python 3.12, but you have Python $PYTHON_VERSION."
        echo "Attempting to install Sage Attention from source (building from GitHub)..."
        if pip install "git+https://github.com/thu-ml/SageAttention@1269374b6a1dede796464d57aa53dd2963436f14#egg=sageattention" --no-build-isolation; then
            echo "✅ Sage Attention successfully installed from source."
        elif pip install "git+https://github.com/thu-ml/SageAttention#egg=sageattention" --no-build-isolation; then
            echo "✅ Sage Attention successfully installed from source (latest version)."
        else
            echo "⚠️  Sage Attention installation from source failed. This is optional - ComfyUI can run without it."
            echo "ComfyUI will work fine without it (just don't use the --use-sage-attention flag)."
        fi
    else
        echo "Python 3.12 detected, downloading Sage Attention 2.1.1 for Linux from Hugging Face..."
        WHEEL_FILENAME="sageattention-2.1.1-cp312-cp312-linux_x86_64.whl"
        wget -O "$WHEEL_FILENAME" "$SAGE_WHL_URL_LINUX" || {
            echo "⚠️  Sage Attention download failed, attempting fallback from source..."
            pip install "git+https://github.com/thu-ml/SageAttention@1269374b6a1dede796464d57aa53dd2963436f14#egg=sageattention" --no-build-isolation || {
                echo "⚠️  Sage Attention installation failed. This is optional - ComfyUI can run without it."
                echo "You can install it manually later if needed, or use ComfyUI without the --use-sage-attention flag."
            }
        }
        if [ -f "$WHEEL_FILENAME" ]; then
            echo "Installing Sage Attention 2.1.1 (in Venv)..."
            pip install "./$WHEEL_FILENAME" || {
                echo "⚠️  Sage Attention wheel installation failed, attempting to install from source..."
                pip install "git+https://github.com/thu-ml/SageAttention@1269374b6a1dede796464d57aa53dd2963436f14#egg=sageattention" --no-build-isolation || {
                    echo "⚠️  Sage Attention installation failed, but continuing..."
                }
            }
            rm -f "$WHEEL_FILENAME"
        fi
    fi
fi

# 8.5. Verify and Fix Sage Attention (GLIBC compatibility)
echo "## 8.5. Verifying Sage Attention installation..."
if python -c "from sageattention import sageattn" 2>/dev/null; then
    echo "✅ Sage Attention is installed and importable."
else
    echo "⚠️  Sage Attention installation verification failed (likely GLIBC compatibility issue)."
    echo "Rebuilding Sage Attention from source to match system GLIBC version..."
    
    echo "Checking current GLIBC version..."
    ldd --version | head -1 || echo "Could not check GLIBC version"
    
    echo "Uninstalling existing sageattention..."
    pip uninstall -y sageattention || echo "sageattention not installed or already removed"
    
    echo "Installing build dependencies..."
    pip install --upgrade pip setuptools wheel ninja
    
    echo "Installing sageattention from source (this may take a while)..."
    if pip install --no-binary sageattention sageattention; then
        echo "Verifying rebuilt installation..."
        if python -c "from sageattention import sageattn; print('sageattention imported successfully!')" 2>/dev/null; then
            echo "✅ Sage Attention successfully rebuilt and installed from source!"
        else
            echo "⚠️  Sage Attention rebuild verification failed, but continuing..."
            echo "ComfyUI will work fine without it (just don't use the --use-sage-attention flag)."
        fi
    else
        echo "⚠️  Sage Attention rebuild from source failed, but continuing..."
        echo "ComfyUI will work fine without it (just don't use the --use-sage-attention flag)."
    fi
fi

# 9. Clone ComfyUI-Manager
echo "## 10. Cloning ComfyUI-Manager into custom_nodes..."
mkdir -p custom_nodes
cd custom_nodes
check_error "Changing directory to custom_nodes"

if [ -d "comfyui-manager" ]; then
    echo "ComfyUI-Manager already exists, skipping clone."
else
    git clone https://github.com/ltdrdata/ComfyUI-Manager comfyui-manager
    check_error "ComfyUI-Manager git clone"
fi

# Go back to the main ComfyUI directory
cd .. 
check_error "Returning to $COMFYUI_DIR"

# 10. Create a Launch Script
echo "## 11. Creating Venv-ready launch script: launch_comfyui.sh"
LAUNCH_SCRIPT="../launch_comfyui.sh"

cat << EOF > "$LAUNCH_SCRIPT"
#!/bin/bash
# ComfyUI Launcher script - Created by $USER on $(date)

# Navigate to the ComfyUI directory (relative to the script's location)
cd "$(dirname "\$0")/$COMFYUI_DIR"

# Activate the Virtual Environment
source "../$VENV_DIR/bin/activate"

# Launch ComfyUI (with Sage Attention if available)
if python -c "import sageattention" 2>/dev/null; then
    echo "Launching ComfyUI with --use-sage-attention flag..."
    python main.py --use-sage-attention --reserve-vram 4
else
    echo "Launching ComfyUI (Sage Attention not available, using default attention)..."
    python main.py --reserve-vram 4
fi

# Deactivate the Venv when the script finishes (optional, but good practice)
deactivate
EOF

chmod +x "$LAUNCH_SCRIPT"
echo "✅ Launch script created at: $LAUNCH_SCRIPT"

echo "---"
echo "Installation complete!"
echo "To launch ComfyUI, run the following command from the parent directory:"
echo "./launch_comfyui.sh"
echo ""
echo "ComfyUI will be accessible at: http://127.0.0.1:8188"
echo "Remember to download models/checkpoints into the '$COMFYUI_DIR/models/checkpoints' folder."
echo "---"
