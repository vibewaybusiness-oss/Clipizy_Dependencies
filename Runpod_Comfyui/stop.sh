#!/bin/bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Stopping all ComfyUI services..."

lsof -ti:8188 | xargs -r kill -9 2>/dev/null || true
ps aux | grep "[p]ython.*main.py.*--port.*8188" | awk '{print $2}' | xargs -r kill -9 2>/dev/null || true
pkill -f "pod_worker.py" || true

sleep 2

if lsof -ti:8188 > /dev/null 2>&1 || pgrep -f "python.*main.py.*--port.*8188" > /dev/null || pgrep -f "pod_worker" > /dev/null; then
    echo "Force killing remaining processes..."
    lsof -ti:8188 | xargs -r kill -9 2>/dev/null || true
    ps aux | grep "[p]ython.*main.py.*--port.*8188" | awk '{print $2}' | xargs -r kill -9 2>/dev/null || true
    pkill -9 -f "pod_worker.py" || true
fi

echo "All ComfyUI services stopped."

