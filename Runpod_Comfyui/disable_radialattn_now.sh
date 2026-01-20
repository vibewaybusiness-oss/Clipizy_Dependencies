#!/bin/bash
cd "$(dirname "$0")"

CUSTOM_NODES_DIR="ComfyUI/custom_nodes"
RADIAL_DIR="$CUSTOM_NODES_DIR/ComfyUI-RadialAttn"
RADIAL_DISABLED="$CUSTOM_NODES_DIR/ComfyUI-RadialAttn.disabled"

if [ -d "$RADIAL_DIR" ]; then
    echo "Disabling ComfyUI-RadialAttn..."
    if mv "$RADIAL_DIR" "$RADIAL_DISABLED" 2>/dev/null; then
        echo "✓ Successfully disabled ComfyUI-RadialAttn"
    else
        echo "✗ Failed to rename directory. Trying to disable __init__.py..."
        if [ -f "$RADIAL_DIR/__init__.py" ]; then
            mv "$RADIAL_DIR/__init__.py" "$RADIAL_DIR/__init__.py.disabled" 2>/dev/null && \
                echo "✓ Disabled __init__.py" || \
                echo "✗ Failed to disable __init__.py"
        fi
    fi
elif [ -d "$RADIAL_DISABLED" ]; then
    echo "✓ ComfyUI-RadialAttn is already disabled"
else
    echo "ℹ️  ComfyUI-RadialAttn not found"
fi

echo ""
echo "Killing processes on port 8188..."
PORT=8188
if command -v lsof >/dev/null 2>&1; then
    PIDS=$(lsof -ti:$PORT 2>/dev/null || true)
    if [ -n "$PIDS" ]; then
        echo "Found PIDs: $PIDS"
        echo "$PIDS" | xargs kill -9 2>/dev/null && echo "✓ Killed processes" || echo "⚠️  Some processes may still be running"
        sleep 2
    else
        echo "✓ No processes found on port $PORT"
    fi
fi

PYTHON_PIDS=$(pgrep -f "python.*main.py.*8188" 2>/dev/null || true)
if [ -n "$PYTHON_PIDS" ]; then
    echo "Found Python processes: $PYTHON_PIDS"
    echo "$PYTHON_PIDS" | xargs kill -9 2>/dev/null && echo "✓ Killed Python processes" || true
    sleep 2
fi

echo ""
echo "Done! You can now start ComfyUI."
