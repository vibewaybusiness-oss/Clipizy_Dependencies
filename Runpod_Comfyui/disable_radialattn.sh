#!/bin/bash
cd "$(dirname "$0")/ComfyUI/custom_nodes"

if [ -d "ComfyUI-RadialAttn" ]; then
    mv ComfyUI-RadialAttn ComfyUI-RadialAttn.disabled
    echo "✓ Disabled ComfyUI-RadialAttn (renamed to ComfyUI-RadialAttn.disabled)"
elif [ -d "ComfyUI-RadialAttn.disabled" ]; then
    echo "✓ ComfyUI-RadialAttn is already disabled"
else
    echo "✗ ComfyUI-RadialAttn not found"
fi

echo ""
echo "Checking for processes on port 8188..."
if command -v lsof >/dev/null 2>&1; then
    pids=$(lsof -ti:8188 2>/dev/null)
    if [ -n "$pids" ]; then
        echo "Found processes on port 8188: $pids"
        echo "Kill them with: lsof -ti:8188 | xargs kill -9"
    else
        echo "No processes found on port 8188"
    fi
else
    echo "lsof not available, checking with netstat..."
    if command -v netstat >/dev/null 2>&1; then
        netstat -tuln | grep :8188 || echo "Port 8188 is free"
    fi
fi
