#!/bin/bash
set -e
SCRIPT_DIR="/root/Clipizy_Dependencies/Runpod_Comfyui"
COMFYUI_PORT="8188"
QUEUE_NAMES_STR="image_generator,video_generator"
cd "$SCRIPT_DIR"

source venv/bin/activate
PYTHON_BIN="$SCRIPT_DIR/venv/bin/python"

wait_for_port() {
    local port=$1
    local max_wait=${2:-60}
    local wait_time=0
    local check_interval=2
    
    while [ $wait_time -lt $max_wait ]; do
        if lsof -ti:$port > /dev/null 2>&1; then
            if command -v nc >/dev/null 2>&1; then
                if nc -z 127.0.0.1 $port 2>/dev/null; then
                    return 0
                fi
            elif command -v timeout >/dev/null 2>&1; then
                if timeout 1 bash -c "echo > /dev/tcp/127.0.0.1/$port" 2>/dev/null; then
                    return 0
                fi
            elif bash -c "echo > /dev/tcp/127.0.0.1/$port" 2>/dev/null; then
                return 0
            else
                if lsof -ti:$port > /dev/null 2>&1; then
                    return 0
                fi
            fi
        fi
        sleep $check_interval
        wait_time=$((wait_time + check_interval))
    done
    return 1
}

scan_and_update_models() {
    local comfyui_json="$SCRIPT_DIR/comfyui.json"
    local models_dir="$SCRIPT_DIR/ComfyUI/models"
    
    if [ ! -f "$comfyui_json" ]; then
        return 0
    fi
    
    echo "Scanning models directory and updating comfyui.json..."
    
    $PYTHON_BIN -c "
import json
import os
from pathlib import Path

comfyui_json = Path('$comfyui_json')
models_dir = Path('$models_dir')

if not comfyui_json.exists():
    exit(0)

with open(comfyui_json, 'r') as f:
    config = json.load(f)

if 'models' not in config:
    config['models'] = {}

model_extensions = {'.safetensors', '.ckpt', '.pt', '.pth', '.bin', '.onnx', '.pkl'}
new_models_found = []
updated = False

for model_type in config['models']:
    model_type_dir = models_dir / model_type
    if not model_type_dir.exists():
        continue
    
    if model_type not in config['models']:
        config['models'][model_type] = {}
    
    for model_file in model_type_dir.iterdir():
        if not model_file.is_file():
            continue
        
        if model_file.suffix.lower() not in model_extensions:
            continue
        
        model_name = model_file.name
        model_key = model_file.stem
        
        found_existing = False
        existing_key = None
        
        if model_key in config['models'][model_type]:
            found_existing = True
            existing_key = model_key
        else:
            for key, model_info in config['models'][model_type].items():
                if model_info.get('name', '') == model_name:
                    found_existing = True
                    existing_key = key
                    break
        
        if not found_existing:
            config['models'][model_type][model_key] = {
                'name': model_name,
                'url': ''
            }
            new_models_found.append(f'{model_type}/{model_name}')
            updated = True
        elif existing_key and not config['models'][model_type][existing_key].get('url', ''):
            if config['models'][model_type][existing_key].get('name') != model_name:
                config['models'][model_type][existing_key]['name'] = model_name
                updated = True

if updated:
    with open(comfyui_json, 'w') as f:
        json.dump(config, f, indent=2)
    
    if new_models_found:
        print('⚠️  ATTENTION: Found new models without download URLs:')
        for model in new_models_found:
            print(f'  - {model}')
        print('Please add download URLs to comfyui.json for automatic model management.')
    else:
        print('Updated model names in comfyui.json')
else:
    print('All models are already registered in comfyui.json')
" || echo "⚠️  Failed to scan models directory"
}

echo "⏳ Waiting for ComfyUI server to be ready on port $COMFYUI_PORT..."
if ! wait_for_port $COMFYUI_PORT 600; then
    echo "❌ ComfyUI server did not become ready on port $COMFYUI_PORT within 600 seconds"
    echo "   Please check the ComfyUI server terminal window for errors"
    exit 1
fi

echo "✅ ComfyUI server is ready"
scan_and_update_models
echo "🚀 Starting pod worker (queues: $QUEUE_NAMES_STR)..."
COMFYUI_SERVER="127.0.0.1:$COMFYUI_PORT" QUEUE_NAMES="$QUEUE_NAMES_STR" $PYTHON_BIN pod_worker.py
