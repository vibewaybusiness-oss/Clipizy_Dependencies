#!/bin/bash
# Script to fix GLIBC compatibility issue with sageattention
# This rebuilds sageattention from source to match the system's GLIBC version

set -e

VENV_PATH="/root/Clipizy_Dependencies/Runpod_Comfyui/venv"
PYTHON="${VENV_PATH}/bin/python"
PIP="${VENV_PATH}/bin/pip"

echo "Checking current GLIBC version..."
ldd --version | head -1 || echo "Could not check GLIBC version"

echo ""
echo "Uninstalling existing sageattention..."
${PIP} uninstall -y sageattention || echo "sageattention not installed or already removed"

echo ""
echo "Installing build dependencies..."
${PIP} install --upgrade pip setuptools wheel ninja

echo ""
echo "Installing sageattention from source (this may take a while)..."
${PIP} install --no-binary sageattention sageattention

echo ""
echo "Verifying installation..."
${PYTHON} -c "from sageattention import sageattn; print('sageattention imported successfully!')" || {
    echo "ERROR: Failed to import sageattention"
    exit 1
}

echo ""
echo "✓ sageattention has been successfully rebuilt and installed!"

