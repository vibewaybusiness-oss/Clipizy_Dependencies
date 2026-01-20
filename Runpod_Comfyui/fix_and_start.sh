#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Fixing ComfyUI Issues ==="
echo ""

echo "1. Disabling ComfyUI-RadialAttn..."
if [ -d "ComfyUI/custom_nodes/ComfyUI-RadialAttn" ]; then
    mv ComfyUI/custom_nodes/ComfyUI-RadialAttn ComfyUI/custom_nodes/ComfyUI-RadialAttn.disabled 2>/dev/null && \
        echo "   ✓ Disabled ComfyUI-RadialAttn" || \
        echo "   ✗ Failed to disable (may need manual removal)"
elif [ -d "ComfyUI/custom_nodes/ComfyUI-RadialAttn.disabled" ]; then
    echo "   ✓ Already disabled"
else
    echo "   ℹ️  Not found"
fi

echo ""
echo "2. Cleaning up port 8188..."
PORT=8188
PIDS=$(lsof -ti:$PORT 2>/dev/null || true)
if [ -n "$PIDS" ]; then
    echo "   Found processes: $PIDS"
    echo "$PIDS" | xargs kill -9 2>/dev/null && echo "   ✓ Killed processes" || echo "   ⚠️  Some processes may still be running"
    sleep 2
else
    echo "   ✓ Port is free"
fi

PYTHON_PIDS=$(pgrep -f "python.*main.py.*8188" 2>/dev/null || true)
if [ -n "$PYTHON_PIDS" ]; then
    echo "   Found Python processes: $PYTHON_PIDS"
    echo "$PYTHON_PIDS" | xargs kill -9 2>/dev/null && echo "   ✓ Killed Python processes" || true
    sleep 2
fi

echo ""
echo "3. Verifying port is free..."
if lsof -ti:$PORT >/dev/null 2>&1; then
    echo "   ⚠️  Port $PORT is still in use. You may need to:"
    echo "      lsof -ti:$PORT | xargs kill -9"
else
    echo "   ✓ Port $PORT is now free"
fi

echo ""
echo "=== Ready to start ComfyUI ==="
echo "You can now run:"
echo "  cd ComfyUI && python main.py --port 8188 --highvram --reserve-vram 3"
echo ""
echo "Or use the start script:"
echo "  ./start.sh --queue <queue_name> --port 8188"
