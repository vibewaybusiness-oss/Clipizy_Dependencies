#!/bin/bash
# ComfyUI Launcher script - Created by root on Sun Dec 14 16:07:22 CET 2025

# Navigate to the ComfyUI directory (relative to the script's location)
cd "./ComfyUI"

# Activate the Virtual Environment
source "../venv/bin/activate"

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
