#!/bin/bash

set -e
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

WSL_DISTRO_NAME=""
if [ -f "/mnt/c/Windows/System32/wsl.exe" ]; then
    WSL_DISTRO_NAME=$(wsl.exe --list --verbose 2>/dev/null | grep -E '^\s*\*' | awk '{print $2}' | head -1 || echo "")
fi
if [ -z "$WSL_DISTRO_NAME" ]; then
    WSL_DISTRO_NAME="Ubuntu-20.04"
fi

QUEUE_NAMES=()
COMFYUI_PORT=8188
PYTHON_BIN=""
STANDALONE_MODE=false
USE_SAGE_ATTENTION=false

parse_arguments() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            --queue)
                if [ -n "$2" ]; then
                    QUEUE_NAMES+=("$2")
                    shift 2
                else
                    echo "Error: --queue requires a queue name"
                    exit 1
                fi
                ;;
            --port)
                if [ -n "$2" ]; then
                    COMFYUI_PORT="$2"
                    shift 2
                else
                    echo "Error: --port requires a port number"
                    exit 1
                fi
                ;;
            --use-sage-attention)
                USE_SAGE_ATTENTION=true
                shift
                ;;
            --help|-h)
                echo "Usage: $0 [OPTIONS]"
                echo ""
                echo "Options:"
                echo "  --queue QUEUE_NAME       Queue name(s) to fetch jobs from (can be specified multiple times)"
                echo "  --port PORT              ComfyUI server port (default: 8188)"
                echo "  --use-sage-attention     Install and enable SageAttention custom node"
                echo "  --help, -h               Show this help message"
                echo ""
                echo "Example:"
                echo "  $0 --queue image_generator --queue video_generator --port 8188"
                echo "  $0 --queue image --port 8188 --use-sage-attention"
                echo ""
                exit 0
                ;;
            *)
                echo "Unknown option: $1"
                echo "Use --help for usage information"
                exit 1
                ;;
        esac
    done

    if [ ${#QUEUE_NAMES[@]} -eq 0 ]; then
        echo "Error: At least one --queue QUEUE_NAME is required"
        echo "Usage: $0 --queue QUEUE_NAME [--queue QUEUE_NAME2 ...] [--port PORT]"
        exit 1
    fi

    export COMFYUI_PORT="$COMFYUI_PORT"
    export USE_SAGE_ATTENTION="$USE_SAGE_ATTENTION"
}

load_vram_config() {
    STANDALONE_MODE=false

    if [ -f "$ROOT_DIR/load_vram_settings.sh" ]; then
        source "$ROOT_DIR/load_vram_settings.sh"
        export_vram_env "comfyui"
        if [ -n "$WORKER_VRAM_GB" ]; then
            export COMFYUI_VRAM_GB="$WORKER_VRAM_GB"
            if [ "$COMFYUI_VRAM_GB" = "elastic" ]; then
                calculated_vram=$(calculate_comfyui_vram)
                if [ "$calculated_vram" != "elastic" ]; then
                    if command -v python3 >/dev/null 2>&1; then
                        rounded_vram=$(python3 -c "print(round(float('$calculated_vram'), 2))")
                    else
                        rounded_vram=$(awk "BEGIN {printf \"%.2f\", $calculated_vram}")
                    fi
                    echo "📊 [VRAM] ComfyUI VRAM allocation: ${rounded_vram}GB (calculated from total VRAM minus other allocations)"
                else
                    echo "📊 [VRAM] ComfyUI VRAM allocation: elastic (uses maximum available after other workers)"
                fi
            else
                if command -v python3 >/dev/null 2>&1; then
                    rounded_vram=$(python3 -c "print(round(float('$COMFYUI_VRAM_GB'), 2))")
                else
                    rounded_vram=$(awk "BEGIN {printf \"%.2f\", $COMFYUI_VRAM_GB}")
                fi
                echo "📊 [VRAM] ComfyUI VRAM allocation: ${rounded_vram}GB"
            fi
        else
            STANDALONE_MODE=true
        fi
    else
        STANDALONE_MODE=true
    fi

    if [ "$STANDALONE_MODE" = "true" ]; then
        if command -v nvidia-smi >/dev/null 2>&1; then
            total_vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{print $1/1024}')
            if [ -n "$total_vram" ] && [ "$total_vram" != "0" ]; then
                export COMFYUI_VRAM_GB="$total_vram"
                if command -v python3 >/dev/null 2>&1; then
                    rounded_vram=$(python3 -c "print(round(float('$total_vram'), 2))")
                else
                    rounded_vram=$(awk "BEGIN {printf \"%.2f\", $total_vram}")
                fi
                echo "📊 [VRAM] ComfyUI running standalone - using all available VRAM: ${rounded_vram}GB"
            else
                export COMFYUI_VRAM_GB="elastic"
                echo "📊 [VRAM] ComfyUI running standalone - VRAM detection failed, using elastic mode"
            fi
        else
            export COMFYUI_VRAM_GB="elastic"
            echo "📊 [VRAM] ComfyUI running standalone - nvidia-smi not available, using elastic mode"
        fi
    fi
}

validate_environment() {
    if [ ! -d "venv" ]; then
        echo "Error: Virtual environment not found. Please run setup.sh first."
        exit 1
    fi

    if [ ! -d "ComfyUI" ]; then
        echo "Error: ComfyUI directory not found. Please run setup.sh first."
        exit 1
    fi

    source venv/bin/activate
    PYTHON_BIN="$SCRIPT_DIR/venv/bin/python"

    echo "Ensuring websocket-client is installed..."
    $PYTHON_BIN -m pip install -q websocket-client 2>/dev/null || $PYTHON_BIN -m pip install websocket-client

    if [ ! -f "$PYTHON_BIN" ]; then
        echo "Error: Python executable not found in venv. Please run setup.sh first."
        exit 1
    fi
}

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

wait_for_port_free() {
    local port=$1
    local max_wait=${2:-30}
    local wait_time=0
    local check_interval=1
    
    while [ $wait_time -lt $max_wait ]; do
        local pids=$(lsof -ti:$port 2>/dev/null || true)
        if [ -z "$pids" ]; then
            if command -v nc >/dev/null 2>&1; then
                if ! nc -z 127.0.0.1 $port 2>/dev/null; then
                    if ! nc -z ::1 $port 2>/dev/null; then
                        return 0
                    fi
                fi
            elif command -v timeout >/dev/null 2>&1; then
                if ! timeout 1 bash -c "echo > /dev/tcp/127.0.0.1/$port" 2>/dev/null; then
                    if ! timeout 1 bash -c "echo > /dev/tcp/[::1]/$port" 2>/dev/null; then
                        return 0
                    fi
                fi
            elif ! bash -c "echo > /dev/tcp/127.0.0.1/$port" 2>/dev/null; then
                if ! bash -c "echo > /dev/tcp/[::1]/$port" 2>/dev/null; then
                    return 0
                fi
            fi
        fi
        sleep $check_interval
        wait_time=$((wait_time + check_interval))
    done
    return 1
}

cleanup_port() {
    local port=$1
    local max_attempts=10
    local attempt=0
    
    while [ $attempt -lt $max_attempts ]; do
        local pids=$(lsof -ti:$port 2>/dev/null || true)
        
        if [ -z "$pids" ]; then
            if wait_for_port_free $port 10; then
                sleep 3
                if wait_for_port_free $port 5; then
                    return 0
                fi
            fi
            attempt=$((attempt + 1))
            if [ $attempt -lt $max_attempts ]; then
                echo "  ⏳ Port $port may be in TIME_WAIT state, waiting longer (attempt $attempt/$max_attempts)..."
                sleep 5
            fi
            continue
        fi
        
        echo "  🧹 Found processes on port $port: $pids"
        echo "$pids" | xargs -r kill -9 2>/dev/null || true
        sleep 3
        
        ps aux | grep "[p]ython.*main.py.*--port.*$port" | awk '{print $2}' | xargs -r kill -9 2>/dev/null || true
        sleep 2
        
        pids=$(pgrep -f "python.*main.py.*--port.*$port" 2>/dev/null || true)
        if [ -n "$pids" ]; then
            echo "  🧹 Killing ComfyUI processes by pattern: $pids"
            echo "$pids" | xargs -r kill -9 2>/dev/null || true
            sleep 3
        fi
        
        pids=$(lsof -ti:$port 2>/dev/null || true)
        if [ -z "$pids" ]; then
            if wait_for_port_free $port 10; then
                sleep 3
                if wait_for_port_free $port 5; then
                    return 0
                fi
            fi
        else
            echo "  🧹 Force killing remaining processes: $pids"
            echo "$pids" | xargs -r kill -9 2>/dev/null || true
            sleep 4
        fi
        
        attempt=$((attempt + 1))
        if [ $attempt -lt $max_attempts ]; then
            echo "  ⏳ Port cleanup attempt $attempt/$max_attempts..."
            sleep 3
        fi
    done
    
    echo "  ⚠️  Port $port cleanup failed after $max_attempts attempts"
    echo "  🔍 Checking port status:"
    lsof -i:$port 2>/dev/null || echo "  (lsof not available)"
    if command -v ss >/dev/null 2>&1; then
        ss -tuln 2>/dev/null | grep ":$port " || true
    elif command -v netstat >/dev/null 2>&1; then
        netstat -tuln 2>/dev/null | grep ":$port " || true
    fi
    return 1
}

list_comfyui_instances() {
    echo "📋 Listing all ComfyUI instances..."
    local instances_found=0
    
    if command -v docker >/dev/null 2>&1; then
        for port in 8188 8189 8190 8191 8192; do
            local containers=$(docker ps --filter "publish=$port" --format "{{.Names}}:{{.ID}}" 2>/dev/null || true)
            if [ -n "$containers" ]; then
                for container_info in $containers; do
                    local container_name=$(echo "$container_info" | cut -d: -f1)
                    local container_id=$(echo "$container_info" | cut -d: -f2)
                    if echo "$container_name" | grep -qi "comfy"; then
                        echo "  🐳 Found Docker container: $container_name (ID: ${container_id:0:12}, Port: $port)"
                        instances_found=$((instances_found + 1))
                    fi
                done
            fi
        done
        local comfy_containers=$(docker ps --filter "name=comfy" --format "{{.Names}}:{{.ID}}" 2>/dev/null || true)
        if [ -n "$comfy_containers" ]; then
            for container_info in $comfy_containers; do
                local container_name=$(echo "$container_info" | cut -d: -f1)
                local container_id=$(echo "$container_info" | cut -d: -f2)
                echo "  🐳 Found Docker container: $container_name (ID: ${container_id:0:12})"
                instances_found=$((instances_found + 1))
            done
        fi
    fi
    
    for pid_file in "$SCRIPT_DIR"/comfyui_*.pid; do
        if [ -f "$pid_file" ]; then
            local pid=$(cat "$pid_file" 2>/dev/null || echo "")
            local port=$(basename "$pid_file" | sed 's/comfyui_\(.*\)\.pid/\1/')
            if [ -n "$pid" ] && ps -p "$pid" > /dev/null 2>&1; then
                echo "  ✓ Found ComfyUI instance: PID=$pid, Port=$port"
                instances_found=$((instances_found + 1))
            else
                echo "  ⊘ Stale PID file: $pid_file (process not running)"
            fi
        fi
    done
    
    local process_pids=$(ps aux | grep "[p]ython.*main.py.*--port" | awk '{print $2}' | sort -u)
    if [ -n "$process_pids" ]; then
        for pid in $process_pids; do
            local port=$(ps -p "$pid" -o args= 2>/dev/null | sed -n 's/.*--port[[:space:]]*\([0-9]*\).*/\1/p' | head -1)
            if [ -z "$port" ]; then
                port="unknown"
            fi
            echo "  ✓ Found ComfyUI process: PID=$pid, Port=$port"
            instances_found=$((instances_found + 1))
        done
    fi
    
    if command -v lsof >/dev/null 2>&1; then
        local all_listening_pids=$(lsof -ti -sTCP:LISTEN 2>/dev/null | sort -u)
        if [ -n "$all_listening_pids" ]; then
            for pid in $all_listening_pids; do
                if ps -p "$pid" > /dev/null 2>&1; then
                    local cmd=$(ps -p "$pid" -o args= 2>/dev/null | head -1)
                    if echo "$cmd" | grep -q "main.py.*--port"; then
                        local port=$(echo "$cmd" | sed -n 's/.*--port[[:space:]]*\([0-9]*\).*/\1/p' | head -1)
                        if [ -z "$port" ]; then
                            port=$(lsof -p "$pid" 2>/dev/null | grep LISTEN | awk '{print $9}' | cut -d: -f2 | head -1 || echo "unknown")
                        fi
                        echo "  ✓ Found process on ComfyUI port: PID=$pid, Port=$port"
                        instances_found=$((instances_found + 1))
                    fi
                fi
            done
        fi
    else
        for port in 8188 8189 8190 8191 8192; do
            local port_pids=$(lsof -ti:$port 2>/dev/null | sort -u)
            if [ -n "$port_pids" ]; then
                for pid in $port_pids; do
                    if ps -p "$pid" > /dev/null 2>&1; then
                        echo "  ✓ Found process on port $port: PID=$pid"
                        instances_found=$((instances_found + 1))
                    fi
                done
            fi
        done
    fi
    
    if [ $instances_found -eq 0 ]; then
        echo "  ℹ️  No running ComfyUI instances found"
    else
        echo "  📊 Total instances found: $instances_found"
    fi
    
    return $instances_found
}

shutdown_all_comfyui_instances() {
    local exclude_pid="${1:-}"
    echo "🛑 Shutting down all ComfyUI instances..."
    
    local runner_lock="$SCRIPT_DIR/server_runner_${COMFYUI_PORT}.lock"
    if [ -f "$runner_lock" ]; then
        runner_pid=$(cat "$runner_lock" 2>/dev/null || echo "")
        if [ -n "$runner_pid" ] && [ "$runner_pid" != "$$" ]; then
            if ps -p "$runner_pid" > /dev/null 2>&1; then
                echo "  🧹 Stopping existing server runner: $runner_pid"
                kill -9 "$runner_pid" 2>/dev/null || true
                sleep 2
            fi
        fi
        rm -f "$runner_lock" 2>/dev/null || true
    fi
    
    pgrep -f "ComfyUI_Server_runner.sh" | while read pid; do
        if [ -n "$exclude_pid" ] && [ "$pid" = "$exclude_pid" ]; then
            continue
        fi
        echo "  🧹 Killing server runner process: $pid"
        kill -9 "$pid" 2>/dev/null || true
    done
    sleep 1
    
    if command -v docker >/dev/null 2>&1; then
        docker stop comfyui 2>/dev/null || true
        for port in 8188 8189 8190 8191 8192; do
            docker ps --filter "publish=$port" --format "{{.Names}}" 2>/dev/null | grep -i comfy | while read container; do
                echo "  🐳 Stopping Docker container: $container"
                docker stop "$container" >/dev/null 2>&1 || true
            done
        done
    fi
    
    rm -f "$SCRIPT_DIR"/comfyui_*.pid 2>/dev/null || true
    rm -f "$SCRIPT_DIR"/comfyui_*.lock 2>/dev/null || true
    
    for port in 8188 8189 8190 8191 8192; do
        local port_pids=$(lsof -ti:$port 2>/dev/null || true)
        if [ -n "$port_pids" ]; then
            for pid in $port_pids; do
                if [ -n "$exclude_pid" ] && [ "$pid" = "$exclude_pid" ]; then
                    continue
                fi
                echo "  🧹 Killing process on port $port: $pid"
                kill -9 "$pid" 2>/dev/null || true
            done
        fi
    done
    
    local process_pids=$(ps aux | grep "[p]ython.*main.py.*--port" | awk '{print $2}' | sort -u)
    if [ -n "$process_pids" ]; then
        for pid in $process_pids; do
            if [ -n "$exclude_pid" ] && [ "$pid" = "$exclude_pid" ]; then
                continue
            fi
            echo "  🧹 Killing ComfyUI Python process: $pid"
            kill -9 "$pid" 2>/dev/null || true
        done
    fi
    
    pkill -9 -f "python.*main.py.*--port" 2>/dev/null || true
    pkill -9 -f "python.*main.py.*8188" 2>/dev/null || true
    pkill -9 -f "ComfyUI.*main.py" 2>/dev/null || true
    pkill -f "pod_worker.py.*QUEUE_NAMES=" 2>/dev/null || true
    pkill -f "pod_worker.py.*QUEUE_NAME=" 2>/dev/null || true
    
    echo "  ⏳ Waiting for processes to terminate..."
    sleep 2
    
    for port in 8188 8189 8190 8191 8192; do
        local port_pids=$(lsof -ti:$port 2>/dev/null || true)
        if [ -n "$port_pids" ]; then
            for pid in $port_pids; do
                if [ -n "$exclude_pid" ] && [ "$pid" = "$exclude_pid" ]; then
                    continue
                fi
                echo "  🔨 Force killing remaining process on port $port: $pid"
                kill -9 "$pid" 2>/dev/null || true
            done
        fi
    done
    
    pkill -9 -f "python.*main.py.*8188" 2>/dev/null || true
    
    sleep 1
    echo "  ✅ Shutdown complete"
}

check_and_cleanup_existing_instances() {
    echo "🔍 Checking for existing ComfyUI instances..."
    set +e
    list_comfyui_instances
    instances_found=$?
    set -e

    if [ "$instances_found" -gt 0 ] 2>/dev/null || [ "$instances_found" != "0" ]; then
        echo ""
        echo "⚠️  Found $instances_found existing instance(s), shutting down..."
        set +e
        shutdown_all_comfyui_instances
        set -e
        echo "  ⏳ Waiting for cleanup to complete..."
        sleep 5
    fi
}

install_custom_nodes_and_models() {
    local comfyui_json="$SCRIPT_DIR/comfyui.json"
    
    if [ ! -f "$comfyui_json" ]; then
        return 0
    fi
    
    echo "Checking custom nodes and models from comfyui.json..."
    
    local custom_nodes_dir="$SCRIPT_DIR/ComfyUI/custom_nodes"
    local models_dir="$SCRIPT_DIR/ComfyUI/models"
    
    $PYTHON_BIN -c "
import json
import os
import subprocess
import sys
from pathlib import Path

with open('$comfyui_json', 'r') as f:
    config = json.load(f)

custom_nodes_dir = Path('$custom_nodes_dir')
models_dir = Path('$models_dir')

if 'custom_nodes' in config:
    print('Checking custom nodes...')
    use_sage_attention = os.environ.get('USE_SAGE_ATTENTION', 'false').lower() == 'true'
    for node in config['custom_nodes']:
        node_name = node['name']
        node_url = node['url']
        
        if node_name == 'SageAttention' and not use_sage_attention:
            print(f'  ⏭️  Skipping {node_name} (--use-sage-attention flag not set)')
            continue
        
        node_path = custom_nodes_dir / node_name
        
        if not node_path.exists():
            print(f'  Installing {node_name}...')
            original_dir = os.getcwd()
            try:
                os.chdir(str(custom_nodes_dir))
                subprocess.run(['git', 'clone', node_url], check=True, capture_output=True)
                print(f'  ✅ Cloned {node_name}')
                
                if (node_path / 'requirements.txt').exists():
                    print(f'  Installing requirements for {node_name}...')
                    os.chdir(str(node_path))
                    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-r', 'requirements.txt'], check=False)
                    print(f'  ✅ Installed requirements for {node_name}')
                elif (node_path / 'pyproject.toml').exists() or (node_path / 'setup.py').exists():
                    print(f'  Installing {node_name} package...')
                    os.chdir(str(node_path))
                    subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-build-isolation', '.'], check=False)
                    print(f'  ✅ Installed {node_name} package')
            except subprocess.CalledProcessError as e:
                print(f'  ⚠️  Failed to clone {node_name}: {e.stderr.decode() if e.stderr else str(e)}')
            finally:
                os.chdir(str(custom_nodes_dir))
        else:
            if node_name == 'SageAttention' and not use_sage_attention:
                print(f'  ⏭️  {node_name} exists but will not be used (--use-sage-attention flag not set)')
            else:
                print(f'  ✅ {node_name} already exists')

if 'models' in config:
    print('Checking models...')
    for model_type, models_dict in config['models'].items():
        if not models_dict:
            continue
        
        model_type_dir = models_dir / model_type
        model_type_dir.mkdir(parents=True, exist_ok=True)
        
        for model_key, model_info in models_dict.items():
            model_name = model_info.get('name', model_key)
            model_url = model_info.get('url', '')
            
            if not model_url:
                continue
            
            model_path = model_type_dir / model_name
            
            if not model_path.exists():
                print(f'  Downloading {model_name} to {model_type}...')
                try:
                    os.chdir(str(model_type_dir))
                    subprocess.run(['wget', '-q', '--show-progress', '-O', model_name, model_url], check=True)
                    print(f'  ✅ Downloaded {model_name}')
                except subprocess.CalledProcessError as e:
                    print(f'  ⚠️  Failed to download {model_name}: {e}')
            else:
                print(f'  ✅ {model_name} already exists')
" || echo "⚠️  Failed to process comfyui.json"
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

calculate_reserve_vram() {
    local reserved_vram=0
    
    if [ -f "$ROOT_DIR/load_vram_settings.sh" ]; then
        source "$ROOT_DIR/load_vram_settings.sh"
        
        local analyzer_vram=$(get_vram_allocation "analyzer")
        local ollama_vram=$(get_vram_allocation "ollama")
        
        if [ -n "$analyzer_vram" ] && [ "$analyzer_vram" != "elastic" ] && [ "$analyzer_vram" != "null" ]; then
            if command -v python3 >/dev/null 2>&1; then
                reserved_vram=$(python3 -c "print($reserved_vram + $analyzer_vram)")
            elif command -v bc >/dev/null 2>&1; then
                reserved_vram=$(echo "$reserved_vram + $analyzer_vram" | bc)
            else
                reserved_vram=$(awk "BEGIN {print $reserved_vram + $analyzer_vram}")
            fi
        fi
        
        if [ -n "$ollama_vram" ] && [ "$ollama_vram" != "elastic" ] && [ "$ollama_vram" != "null" ]; then
            if command -v python3 >/dev/null 2>&1; then
                reserved_vram=$(python3 -c "print($reserved_vram + $ollama_vram)")
            elif command -v bc >/dev/null 2>&1; then
                reserved_vram=$(echo "$reserved_vram + $ollama_vram" | bc)
            else
                reserved_vram=$(awk "BEGIN {print $reserved_vram + $ollama_vram}")
            fi
        fi
    fi
    
    if [ -n "$reserved_vram" ] && [ "$(echo "$reserved_vram > 0" | awk '{print ($1 > 0)}')" = "1" ]; then
        if command -v python3 >/dev/null 2>&1; then
            echo $(python3 -c "print(round($reserved_vram, 2))")
        elif command -v bc >/dev/null 2>&1; then
            echo $(echo "scale=2; $reserved_vram" | bc)
        else
            echo $(awk "BEGIN {printf \"%.2f\", $reserved_vram}")
        fi
    else
        echo "0"
    fi
}

get_memory_flags() {
    MEMORY_FLAGS=""
    
    local allocated_vram=0
    local has_explicit_limit=false
    
    if [ -n "$COMFYUI_VRAM_GB" ] && [ "$COMFYUI_VRAM_GB" != "elastic" ] && [ "$COMFYUI_VRAM_GB" != "null" ]; then
        allocated_vram="$COMFYUI_VRAM_GB"
        has_explicit_limit=true
    elif [ "$COMFYUI_VRAM_GB" = "elastic" ] || [ -z "$COMFYUI_VRAM_GB" ]; then
        if [ "$STANDALONE_MODE" = "true" ]; then
            if command -v nvidia-smi >/dev/null 2>&1; then
                allocated_vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{print $1/1024}')
            fi
        elif [ -f "$ROOT_DIR/load_vram_settings.sh" ] && [ -n "$(type -t calculate_comfyui_vram)" ]; then
            allocated_vram=$(calculate_comfyui_vram)
            if [ "$allocated_vram" = "elastic" ] || [ -z "$allocated_vram" ]; then
                if command -v nvidia-smi >/dev/null 2>&1; then
                    allocated_vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{print $1/1024}')
                fi
            fi
        else
            if command -v nvidia-smi >/dev/null 2>&1; then
                allocated_vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{print $1/1024}')
            fi
        fi
    fi
    
    if [ -n "$allocated_vram" ] && [ "$allocated_vram" != "0" ] && [ "$allocated_vram" != "elastic" ]; then
        if command -v python3 >/dev/null 2>&1; then
            vram_gb_num=$(python3 -c "print(float('$allocated_vram'))" 2>/dev/null || echo "0")
            if [ "$has_explicit_limit" = "true" ]; then
                if [ "$(echo "$vram_gb_num >= 8" | awk '{print ($1 >= 8)}')" = "1" ]; then
                    MEMORY_FLAGS="--normalvram"
                else
                    MEMORY_FLAGS="--lowvram"
                fi
            else
                if [ "$(echo "$vram_gb_num >= 24" | awk '{print ($1 >= 24)}')" = "1" ]; then
                    MEMORY_FLAGS="--gpu-only"
                elif [ "$(echo "$vram_gb_num >= 16" | awk '{print ($1 >= 16)}')" = "1" ]; then
                    MEMORY_FLAGS="--highvram"
                elif [ "$(echo "$vram_gb_num >= 8" | awk '{print ($1 >= 8)}')" = "1" ]; then
                    MEMORY_FLAGS="--normalvram"
                else
                    MEMORY_FLAGS="--lowvram"
                fi
            fi
        fi
    fi
    
    echo "$MEMORY_FLAGS"
}

launch_in_terminal() {
    local title="$1"
    local script_path="$2"
    local session_name=$(echo "$title" | tr ' ' '_' | tr -cd '[:alnum:]_')
    
    if [ -f "/mnt/c/Users/$USER/AppData/Local/Microsoft/WindowsApps/wt.exe" ] || [ -f "/mnt/c/Windows/System32/wt.exe" ]; then
        wt.exe -w 0 new-tab --title "$title" wsl.exe -d "$WSL_DISTRO_NAME" bash -c "'$script_path'; echo ''; echo 'Service stopped. Press any key to close...'; read -n 1" 2>/dev/null &
        sleep 1
    elif command -v gnome-terminal >/dev/null 2>&1 && [ -n "$DISPLAY" ]; then
        gnome-terminal --title="$title" -- bash -c "'$script_path'; echo ''; echo 'Press any key to close...'; read -n 1" 2>/dev/null &
    elif command -v xterm >/dev/null 2>&1 && [ -n "$DISPLAY" ]; then
        xterm -T "$title" -e bash -c "'$script_path'; echo ''; echo 'Press any key to close...'; read -n 1" 2>/dev/null &
    elif command -v tmux >/dev/null 2>&1; then
        tmux new-session -d -s "$session_name" bash -c "'$script_path'" 2>/dev/null
        echo "   ℹ️  Started in tmux session: $session_name"
        echo "   💡 Attach with: tmux attach -t $session_name"
    else
        echo "   ⚠️  No terminal emulator found, running in background"
        bash "$script_path" > "$ROOT_DIR/${session_name}.log" 2>&1 &
    fi
}

start_comfyui_server_inline() {
    local port=$1
    local pid_file="$SCRIPT_DIR/comfyui_${port}.pid"
    local restart_file="$SCRIPT_DIR/comfyui_${port}.restarts"
    local lock_file="$SCRIPT_DIR/comfyui_${port}.lock"
    
    echo "0" > "$restart_file"
    local restart_count=0
    
    (
    while true; do
        max_wait=30
        wait_count=0
        while [ -f "$lock_file" ]; do
            lock_pid=$(cat "$lock_file" 2>/dev/null || echo "")
            if [ -n "$lock_pid" ] && [ "$lock_pid" != "$$" ] && ps -p "$lock_pid" > /dev/null 2>&1; then
                if [ $wait_count -lt $max_wait ]; then
                    echo "  ⚠️  Another ComfyUI instance is starting (PID $lock_pid), waiting... ($wait_count/$max_wait)"
                    sleep 1
                    wait_count=$((wait_count + 1))
                else
                    echo "  ⚠️  Lock file held too long, removing stale lock..."
                    rm -f "$lock_file" 2>/dev/null || true
                    break
                fi
            else
                rm -f "$lock_file" 2>/dev/null || true
                break
            fi
        done
        
        if ! echo $$ > "$lock_file" 2>/dev/null; then
            echo "  ❌ Failed to acquire lock file, waiting..."
            sleep 2
            continue
        fi
        
        echo "Starting ComfyUI (port $port)..."
        if [ $restart_count -gt 0 ]; then
            echo "  ⚠️  Restart attempt $restart_count after previous crash"
        fi
        
        trap "rm -f '$lock_file' 2>/dev/null || true" EXIT INT TERM
        
        echo "  🧹 Cleaning up port $port before start..."
        cleanup_port $port || true
        
        echo "  🔍 Final port check before starting ComfyUI..."
        final_check_passed=false
        for final_check in $(seq 1 3); do
            if wait_for_port_free $port 5; then
                final_check_passed=true
                break
            fi
            echo "  ⚠️  Port $port still in use (check $final_check/3), cleaning up..."
            lsof -ti:$port | xargs -r kill -9 2>/dev/null || true
            pgrep -f "python.*main.py.*--port.*$port" | xargs -r kill -9 2>/dev/null || true
            sleep 5
        done
        
        if [ "$final_check_passed" != "true" ]; then
            echo "  ⚠️  Port $port may be in TIME_WAIT state, waiting 20 seconds..."
            sleep 20
            if ! wait_for_port_free $port 10; then
                echo "  ❌ Port $port still in use after extended wait, skipping this start attempt"
                rm -f "$lock_file" 2>/dev/null || true
                sleep 5
                continue
            fi
        fi
        
        local current_lock_pid=$(cat "$lock_file" 2>/dev/null || echo "")
        if [ -z "$current_lock_pid" ] || [ "$current_lock_pid" != "$$" ]; then
            if [ -n "$current_lock_pid" ] && ps -p "$current_lock_pid" > /dev/null 2>&1; then
                echo "  ❌ Lock file is held by active process $current_lock_pid, aborting..."
            else
                echo "  🧹 Lock file was stale, re-acquiring..."
                echo $$ > "$lock_file" 2>/dev/null || {
                    echo "  ❌ Failed to re-acquire lock, aborting..."
                    sleep 3
                    continue
                }
            fi
            sleep 1
            continue
        fi
        
        echo "  🔒 Final atomic port check before process start..."
        if ! wait_for_port_free $port 2; then
            echo "  ❌ Port $port became in use during startup, another instance may have started"
            rm -f "$lock_file" 2>/dev/null || true
            sleep 3
            continue
        fi
        
        sleep 1
        
        cd ComfyUI
        
        MEMORY_FLAGS=$(get_memory_flags)
        echo "  📊 Using memory mode: $MEMORY_FLAGS"
        
        if [ -n "$CUDA_MEMORY_FRACTION" ]; then
            echo "  ⚠️  Skipping --reserve-vram (CUDA_MEMORY_FRACTION=${CUDA_MEMORY_FRACTION} already limits VRAM)"
            RESERVE_VRAM_FLAG=""
        else
            RESERVE_VRAM_FLAG="--reserve-vram 4"
            echo "  🔒 Reserving VRAM for other processes: 4GB"
        fi
        
        ATTENTION_FLAGS=""
        if [ "$USE_SAGE_ATTENTION" = "true" ]; then
            ATTENTION_FLAGS="--use-sage-attention"
            echo "  ⚡ SageAttention: enabled"
        fi
        
        echo "  🚀 Starting ComfyUI process..."
        echo "  📝 Command: $PYTHON_BIN -u main.py --port $port $MEMORY_FLAGS $RESERVE_VRAM_FLAG $ATTENTION_FLAGS"
        ($PYTHON_BIN -u main.py --port $port $MEMORY_FLAGS $RESERVE_VRAM_FLAG $ATTENTION_FLAGS > "$SCRIPT_DIR/comfyui_${port}.log" 2>&1) &
        pid=$!
        sleep 2
        
        actual_pid=$(pgrep -f "python.*main.py.*--port.*$port" | head -1 || echo "$pid")
        if [ -z "$actual_pid" ] || [ "$actual_pid" != "$pid" ]; then
            if ps -p "$pid" > /dev/null 2>&1; then
                actual_pid=$pid
            elif [ -n "$actual_pid" ] && ps -p "$actual_pid" > /dev/null 2>&1; then
                pid=$actual_pid
            else
                echo "  ❌ Failed to start ComfyUI process"
                rm -f "$lock_file" 2>/dev/null || true
                restart_count=$((restart_count + 1))
                echo $restart_count > "$restart_file"
                sleep 5
                continue
            fi
        fi
        
        echo $actual_pid > "$pid_file"
        echo "ComfyUI started with PID: $actual_pid on port $port"
        cd "$SCRIPT_DIR"
        
        echo "  ⏳ Waiting for ComfyUI to initialize (checking process and port)..."
        
        checks_passed=0
        max_checks=8
        check_interval=3
        
        for i in $(seq 1 $max_checks); do
            sleep $check_interval
            
            if ! ps -p $actual_pid > /dev/null 2>&1; then
                echo "  ❌ ComfyUI process (PID $actual_pid) died during initialization (check $i/$max_checks)"
                
                if command -v dmesg >/dev/null 2>&1; then
                    echo "  🔍 Checking system logs for OOM killer..."
                    dmesg | tail -20 | grep -i "oom\|killed.*$actual_pid" | tail -5 || echo "  (No OOM messages found)"
                fi
                
                if [ -f "$SCRIPT_DIR/comfyui_${port}.log" ]; then
                    echo "  📋 Last 50 lines of log:"
                    tail -50 "$SCRIPT_DIR/comfyui_${port}.log" | sed 's/^/    /'
                fi
                
                if command -v nvidia-smi >/dev/null 2>&1; then
                    echo "  📊 Current VRAM usage:"
                    nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits | awk '{printf "    Used: %.2f GB / Total: %.2f GB\n", $1/1024, $2/1024}'
                fi
                
                break
            fi
            
            if wait_for_port $port 2; then
                checks_passed=$((checks_passed + 1))
                if [ $checks_passed -ge 2 ]; then
                    echo "  ✅ ComfyUI is running and listening on port $port"
                    echo "0" > "$restart_file"
                    trap - EXIT INT TERM
                    rm -f "$lock_file" 2>/dev/null || true
                    scan_and_update_models
                    break
                fi
            else
                checks_passed=0
            fi
        done
        
        if ps -p $actual_pid > /dev/null 2>&1 && wait_for_port $port 2; then
            echo "0" > "$restart_file"
            rm -f "$lock_file" 2>/dev/null || true
            scan_and_update_models
            while ps -p $actual_pid > /dev/null 2>&1; do
                sleep 10
            done
            echo "  ⚠️  ComfyUI process stopped, cleaning up..."
            
            if command -v dmesg >/dev/null 2>&1; then
                echo "  🔍 Checking system logs for OOM killer..."
                dmesg | tail -20 | grep -i "oom\|killed.*$actual_pid" | tail -5 || echo "  (No OOM messages found)"
            fi
            
            if [ -f "$SCRIPT_DIR/comfyui_${port}.log" ]; then
                echo "  📋 Last 50 lines of log before crash:"
                tail -50 "$SCRIPT_DIR/comfyui_${port}.log" | sed 's/^/    /'
            fi
            
            if command -v nvidia-smi >/dev/null 2>&1; then
                echo "  📊 Current VRAM usage:"
                nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits | awk '{printf "    Used: %.2f GB / Total: %.2f GB\n", $1/1024, $2/1024}'
            fi
            
            if [ -f "$pid_file" ]; then
                rm -f "$pid_file"
            fi
            rm -f "$lock_file" 2>/dev/null || true
            cleanup_port $port || true
            wait_for_port_free $port 15 || true
            restart_count=$((restart_count + 1))
            echo $restart_count > "$restart_file"
            echo "  🔄 Restarting ComfyUI..."
            sleep 5
        else
            if ps -p $actual_pid > /dev/null 2>&1; then
                kill -9 $actual_pid 2>/dev/null || true
            fi
            
            if command -v dmesg >/dev/null 2>&1; then
                echo "  🔍 Checking system logs for OOM killer..."
                dmesg | tail -20 | grep -i "oom\|killed.*$actual_pid" | tail -5 || echo "  (No OOM messages found)"
            fi
            
            if [ -f "$pid_file" ]; then
                rm -f "$pid_file"
            fi
            rm -f "$lock_file" 2>/dev/null || true
            cleanup_port $port || true
            wait_for_port_free $port 10 || true
            restart_count=$((restart_count + 1))
            echo $restart_count > "$restart_file"
            echo "  ❌ ComfyUI failed to start properly (process or port check failed)"
            if [ -f "$SCRIPT_DIR/comfyui_${port}.log" ]; then
                echo "  📋 Last 50 lines of log:"
                tail -50 "$SCRIPT_DIR/comfyui_${port}.log" | sed 's/^/    /'
            fi
            
            if command -v nvidia-smi >/dev/null 2>&1; then
                echo "  📊 Current VRAM usage:"
                nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits | awk '{printf "    Used: %.2f GB / Total: %.2f GB\n", $1/1024, $2/1024}'
            fi
            
            sleep 5
        fi
    done
    ) &
    
    COMFYUI_MONITOR_PID=$!
    
    sleep 20
    
    if [ -f "$SCRIPT_DIR/comfyui_${port}.pid" ]; then
        COMFYUI_PID=$(cat "$SCRIPT_DIR/comfyui_${port}.pid" 2>/dev/null)
        if [ -n "$COMFYUI_PID" ] && ps -p $COMFYUI_PID > /dev/null 2>&1; then
            if wait_for_port $port 15; then
                scan_and_update_models
                echo "Starting workers in parallel (connects to ComfyUI:$port)..."
                cd "$SCRIPT_DIR"
                QUEUE_NAMES_STR=$(IFS=','; echo "${QUEUE_NAMES[*]}")
                COMFYUI_SERVER="127.0.0.1:$port" QUEUE_NAMES="$QUEUE_NAMES_STR" $PYTHON_BIN pod_worker.py
            else
                echo "❌ ComfyUI is running but port $port is not accessible"
                if [ -f "$SCRIPT_DIR/comfyui_${port}.log" ]; then
                    echo "  📋 Last 20 lines of log:"
                    tail -20 "$SCRIPT_DIR/comfyui_${port}.log" | sed 's/^/    /'
                fi
            fi
        else
            echo "❌ Failed to start ComfyUI (process not running)"
            if [ -f "$SCRIPT_DIR/comfyui_${port}.log" ]; then
                echo "  📋 Last 30 lines of log:"
                tail -30 "$SCRIPT_DIR/comfyui_${port}.log" | sed 's/^/    /'
            fi
        fi
    else
        echo "❌ Failed to start ComfyUI (PID file not created)"
    fi
}

create_comfyui_server_script() {
    local script_path="$1"
    local port="$2"
    
    cat > "$script_path" << 'COMFYUI_SERVER_EOF'
#!/bin/bash
set -e
SCRIPT_DIR="__SCRIPT_DIR__"
COMFYUI_PORT="__COMFYUI_PORT__"
ROOT_DIR="__ROOT_DIR__"
cd "$SCRIPT_DIR"

LOCK_FILE="$SCRIPT_DIR/server_runner_${COMFYUI_PORT}.lock"

check_existing_runner() {
    if [ -f "$LOCK_FILE" ]; then
        existing_pid=$(cat "$LOCK_FILE" 2>/dev/null || echo "")
        if [ -n "$existing_pid" ] && [ "$existing_pid" != "$$" ]; then
            if ps -p "$existing_pid" > /dev/null 2>&1; then
                echo "❌ Another server runner is already running (PID $existing_pid)"
                echo "   Please stop it first or wait for it to finish"
                exit 1
            else
                echo "🧹 Removing stale lock file from PID $existing_pid"
                rm -f "$LOCK_FILE"
            fi
        fi
    fi
    echo $$ > "$LOCK_FILE"
    trap "rm -f '$LOCK_FILE'" EXIT INT TERM
}

check_existing_runner

source venv/bin/activate
PYTHON_BIN="$SCRIPT_DIR/venv/bin/python"

if [ -f "$ROOT_DIR/load_vram_settings.sh" ]; then
    source "$ROOT_DIR/load_vram_settings.sh"
    export_vram_env "comfyui"
    if [ -n "$WORKER_VRAM_GB" ]; then
        export COMFYUI_VRAM_GB="$WORKER_VRAM_GB"
    fi
fi

calculate_reserve_vram() {
    local reserved_vram=0
    
    if [ -f "$ROOT_DIR/load_vram_settings.sh" ]; then
        source "$ROOT_DIR/load_vram_settings.sh"
        
        local analyzer_vram=$(get_vram_allocation "analyzer")
        local ollama_vram=$(get_vram_allocation "ollama")
        
        if [ -n "$analyzer_vram" ] && [ "$analyzer_vram" != "elastic" ] && [ "$analyzer_vram" != "null" ]; then
            if command -v python3 >/dev/null 2>&1; then
                reserved_vram=$(python3 -c "print($reserved_vram + $analyzer_vram)")
            elif command -v bc >/dev/null 2>&1; then
                reserved_vram=$(echo "$reserved_vram + $analyzer_vram" | bc)
            else
                reserved_vram=$(awk "BEGIN {print $reserved_vram + $analyzer_vram}")
            fi
        fi
        
        if [ -n "$ollama_vram" ] && [ "$ollama_vram" != "elastic" ] && [ "$ollama_vram" != "null" ]; then
            if command -v python3 >/dev/null 2>&1; then
                reserved_vram=$(python3 -c "print($reserved_vram + $ollama_vram)")
            elif command -v bc >/dev/null 2>&1; then
                reserved_vram=$(echo "$reserved_vram + $ollama_vram" | bc)
            else
                reserved_vram=$(awk "BEGIN {print $reserved_vram + $ollama_vram}")
            fi
        fi
    fi
    
    if [ -n "$reserved_vram" ] && [ "$(echo "$reserved_vram > 0" | awk '{print ($1 > 0)}')" = "1" ]; then
        if command -v python3 >/dev/null 2>&1; then
            echo $(python3 -c "print(round($reserved_vram, 2))")
        elif command -v bc >/dev/null 2>&1; then
            echo $(echo "scale=2; $reserved_vram" | bc)
        else
            echo $(awk "BEGIN {printf \"%.2f\", $reserved_vram}")
        fi
    else
        echo "0"
    fi
}

get_memory_flags() {
    MEMORY_FLAGS=""
    local allocated_vram=0
    local has_explicit_limit=false
    
    if [ -n "$COMFYUI_VRAM_GB" ] && [ "$COMFYUI_VRAM_GB" != "elastic" ] && [ "$COMFYUI_VRAM_GB" != "null" ]; then
        allocated_vram="$COMFYUI_VRAM_GB"
        has_explicit_limit=true
    elif [ "$COMFYUI_VRAM_GB" = "elastic" ] || [ -z "$COMFYUI_VRAM_GB" ]; then
        if command -v nvidia-smi >/dev/null 2>&1; then
            allocated_vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{print $1/1024}')
        fi
    fi
    
    if [ -n "$allocated_vram" ] && [ "$allocated_vram" != "0" ] && [ "$allocated_vram" != "elastic" ]; then
        if command -v python3 >/dev/null 2>&1; then
            vram_gb_num=$(python3 -c "print(float('$allocated_vram'))" 2>/dev/null || echo "0")
            if [ "$has_explicit_limit" = "true" ]; then
                if [ "$(echo "$vram_gb_num >= 8" | awk '{print ($1 >= 8)}')" = "1" ]; then
                    MEMORY_FLAGS="--normalvram"
                else
                    MEMORY_FLAGS="--lowvram"
                fi
            else
                if [ "$(echo "$vram_gb_num >= 24" | awk '{print ($1 >= 24)}')" = "1" ]; then
                    MEMORY_FLAGS="--gpu-only"
                elif [ "$(echo "$vram_gb_num >= 16" | awk '{print ($1 >= 16)}')" = "1" ]; then
                    MEMORY_FLAGS="--highvram"
                elif [ "$(echo "$vram_gb_num >= 8" | awk '{print ($1 >= 8)}')" = "1" ]; then
                    MEMORY_FLAGS="--normalvram"
                else
                    MEMORY_FLAGS="--lowvram"
                fi
            fi
        fi
    fi
    
    echo "$MEMORY_FLAGS"
}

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

wait_for_port_free() {
    local port=$1
    local max_wait=${2:-30}
    local wait_time=0
    local check_interval=1
    
    while [ $wait_time -lt $max_wait ]; do
        local pids=$(lsof -ti:$port 2>/dev/null || true)
        if [ -z "$pids" ]; then
            local port_in_use=false
            if command -v ss >/dev/null 2>&1; then
                if ss -tuln 2>/dev/null | grep -q ":$port "; then
                    port_in_use=true
                fi
            elif command -v netstat >/dev/null 2>&1; then
                if netstat -tuln 2>/dev/null | grep -q ":$port "; then
                    port_in_use=true
                fi
            fi
            
            if [ "$port_in_use" = "false" ]; then
                if command -v nc >/dev/null 2>&1; then
                    if ! nc -z 127.0.0.1 $port 2>/dev/null; then
                        if ! nc -z ::1 $port 2>/dev/null; then
                            return 0
                        fi
                    fi
                elif command -v timeout >/dev/null 2>&1; then
                    if ! timeout 1 bash -c "echo > /dev/tcp/127.0.0.1/$port" 2>/dev/null; then
                        if ! timeout 1 bash -c "echo > /dev/tcp/[::1]/$port" 2>/dev/null; then
                            return 0
                        fi
                    fi
                elif ! bash -c "echo > /dev/tcp/127.0.0.1/$port" 2>/dev/null; then
                    if ! bash -c "echo > /dev/tcp/[::1]/$port" 2>/dev/null; then
                        return 0
                    fi
                fi
            fi
        fi
        sleep $check_interval
        wait_time=$((wait_time + check_interval))
    done
    return 1
}

cleanup_port() {
    local port=$1
    local max_attempts=10
    local attempt=0
    
    echo "  🔍 Checking port $port status..."
    
    while [ $attempt -lt $max_attempts ]; do
        local pids=$(lsof -ti:$port 2>/dev/null || true)
        
        if [ -z "$pids" ]; then
            if wait_for_port_free $port 10; then
                echo "  ✅ Port $port is free"
                sleep 3
                if wait_for_port_free $port 5; then
                    return 0
                fi
            fi
            attempt=$((attempt + 1))
            if [ $attempt -lt $max_attempts ]; then
                echo "  ⏳ Port $port may be in TIME_WAIT state, waiting longer (attempt $attempt/$max_attempts)..."
                sleep 5
            fi
            continue
        fi
        
        echo "  🧹 Found processes on port $port: $pids"
        echo "$pids" | xargs -r kill -9 2>/dev/null || true
        sleep 4
        
        ps aux | grep "[p]ython.*main.py.*--port.*$port" | awk '{print $2}' | xargs -r kill -9 2>/dev/null || true
        sleep 3
        
        ps aux | grep "[p]ython.*ComfyUI.*main.py" | grep -v grep | awk '{print $2}' | xargs -r kill -9 2>/dev/null || true
        sleep 3
        
        pids=$(pgrep -f "python.*main.py.*--port.*$port" 2>/dev/null || true)
        if [ -n "$pids" ]; then
            echo "  🧹 Killing ComfyUI processes by pattern: $pids"
            echo "$pids" | xargs -r kill -9 2>/dev/null || true
            sleep 3
        fi
        
        pids=$(lsof -ti:$port 2>/dev/null || true)
        if [ -n "$pids" ]; then
            echo "  🧹 Force killing remaining processes: $pids"
            echo "$pids" | xargs -r kill -9 2>/dev/null || true
            sleep 4
        fi
        
        pids=$(lsof -ti:$port 2>/dev/null || true)
        if [ -n "$pids" ]; then
            echo "  🧹 Second pass - killing stubborn processes: $pids"
            echo "$pids" | xargs -r kill -9 2>/dev/null || true
            sleep 4
        fi
        
        if wait_for_port_free $port 10; then
            echo "  ✅ Port $port is now free"
            sleep 3
            if wait_for_port_free $port 5; then
                return 0
            fi
        fi
        
        attempt=$((attempt + 1))
        echo "  ⏳ Port $port still in use, retrying (attempt $attempt/$max_attempts)..."
        sleep 3
    done
    
    echo "  ⚠️  Port $port still in use after $max_attempts cleanup attempts"
    echo "  🔍 Checking what's using the port:"
    lsof -i:$port 2>/dev/null || echo "  (lsof not available)"
    netstat -tuln 2>/dev/null | grep ":$port " || true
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

pid_file="$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.pid"
restart_file="$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.restarts"
echo "0" > "$restart_file"
restart_count=0
MAX_CONSECUTIVE_FAILURES=10

while true; do
    echo "Starting ComfyUI (port $COMFYUI_PORT)..."
    if [ $restart_count -gt 0 ]; then
        echo "  ⚠️  Restart attempt $restart_count after previous crash"
    fi
    
    if [ $restart_count -ge $MAX_CONSECUTIVE_FAILURES ]; then
        echo "  ❌ Too many consecutive failures ($restart_count). Stopping restart loop."
        echo "  💡 Please check the logs and fix the issue manually:"
        echo "     tail -100 $SCRIPT_DIR/comfyui_${COMFYUI_PORT}.log"
        echo "  💡 After fixing, restart with: bash $0"
        exit 1
    fi
    
    echo "  🧹 Cleaning up port $COMFYUI_PORT before start..."
    if ! cleanup_port $COMFYUI_PORT; then
        echo "  ❌ Failed to free port $COMFYUI_PORT, waiting longer..."
        sleep 10
        if ! cleanup_port $COMFYUI_PORT; then
            echo "  ❌ Port $COMFYUI_PORT is still in use, aborting start"
            echo "  💡 Try manually: lsof -ti:$COMFYUI_PORT | xargs kill -9"
            sleep 5
            continue
        fi
    fi
    sleep 3
    
    echo "  🔍 Final port check before starting ComfyUI..."
    final_check_passed=false
    for final_check in $(seq 1 3); do
        if wait_for_port_free $COMFYUI_PORT 3; then
            final_check_passed=true
            break
        fi
        echo "  ⚠️  Port $COMFYUI_PORT still in use (check $final_check/3), cleaning up..."
        lsof -ti:$COMFYUI_PORT | xargs -r kill -9 2>/dev/null || true
        pgrep -f "python.*main.py.*--port.*$COMFYUI_PORT" | xargs -r kill -9 2>/dev/null || true
        sleep 5
    done
    
    if [ "$final_check_passed" != "true" ]; then
        echo "  ⚠️  Port $COMFYUI_PORT may be in TIME_WAIT state, waiting 15 seconds..."
        sleep 15
        if ! wait_for_port_free $COMFYUI_PORT 5; then
            echo "  ❌ Port $COMFYUI_PORT still in use after extended wait, skipping this start attempt"
            sleep 5
            continue
        fi
    fi
    
    cd ComfyUI
    
    MEMORY_FLAGS=$(get_memory_flags)
    echo "  📊 Using memory mode: $MEMORY_FLAGS"
    
    if [ -n "$CUDA_MEMORY_FRACTION" ]; then
        echo "  ⚠️  Skipping --reserve-vram (CUDA_MEMORY_FRACTION=${CUDA_MEMORY_FRACTION} already limits VRAM)"
        RESERVE_VRAM_FLAG=""
    else
        RESERVE_VRAM_FLAG="--reserve-vram 4"
        echo "  🔒 Reserving VRAM for other processes: 4GB"
    fi
    
    ATTENTION_FLAGS=""
    if [ "$USE_SAGE_ATTENTION" = "true" ]; then
        ATTENTION_FLAGS="--use-sage-attention"
        echo "  ⚡ SageAttention: enabled"
    fi
    
    echo "  🚀 Starting ComfyUI process..."
    echo "  📝 Command: $PYTHON_BIN -u main.py --port $COMFYUI_PORT $MEMORY_FLAGS $RESERVE_VRAM_FLAG $ATTENTION_FLAGS"
    ($PYTHON_BIN -u main.py --port $COMFYUI_PORT $MEMORY_FLAGS $RESERVE_VRAM_FLAG $ATTENTION_FLAGS > "$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.log" 2>&1) &
    pid=$!
    sleep 0.5
    if ! ps -p "$pid" > /dev/null 2>&1; then
        pid=$(pgrep -f "python.*main.py.*--port.*$COMFYUI_PORT" | head -1)
    fi
    echo $pid > "$pid_file"
    echo "ComfyUI started with PID: $pid on port $COMFYUI_PORT"
    cd "$SCRIPT_DIR"
    
    echo "  ⏳ Waiting for ComfyUI to initialize (checking process and port)..."
    
    checks_passed=0
    max_checks=8
    check_interval=3
    
    for i in $(seq 1 $max_checks); do
        sleep $check_interval
        
        if ! ps -p $pid > /dev/null 2>&1; then
            echo "  ❌ ComfyUI process (PID $pid) died during initialization (check $i/$max_checks)"
            
            if command -v dmesg >/dev/null 2>&1; then
                echo "  🔍 Checking system logs for OOM killer..."
                dmesg | tail -20 | grep -i "oom\|killed.*$pid" | tail -5 || echo "  (No OOM messages found)"
            fi
            
            if [ -f "$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.log" ]; then
                echo "  📋 Last 50 lines of log:"
                tail -50 "$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.log" | sed 's/^/    /'
            fi
            
            if command -v nvidia-smi >/dev/null 2>&1; then
                echo "  📊 Current VRAM usage:"
                nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits | awk '{printf "    Used: %.2f GB / Total: %.2f GB\n", $1/1024, $2/1024}'
            fi
            
            break
        fi
        
        if wait_for_port $COMFYUI_PORT 2; then
            checks_passed=$((checks_passed + 1))
            if [ $checks_passed -ge 2 ]; then
                echo "  ✅ ComfyUI is running and listening on port $COMFYUI_PORT"
                echo "0" > "$restart_file"
                scan_and_update_models
                break
            fi
        else
            checks_passed=0
        fi
    done
    
    if ps -p $pid > /dev/null 2>&1 && wait_for_port $COMFYUI_PORT 2; then
        echo "0" > "$restart_file"
        scan_and_update_models
        echo "  ✅ ComfyUI is running, monitoring process..."
        while ps -p $pid > /dev/null 2>&1; do
            sleep 10
        done
        echo "  ⚠️  ComfyUI process stopped, waiting for port to be released..."
        
        if command -v dmesg >/dev/null 2>&1; then
            echo "  🔍 Checking system logs for OOM killer..."
            dmesg | tail -20 | grep -i "oom\|killed.*$pid" | tail -5 || echo "  (No OOM messages found)"
        fi
        
        if [ -f "$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.log" ]; then
            echo "  📋 Last 50 lines of log before crash:"
            tail -50 "$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.log" | sed 's/^/    /'
        fi
        
        if command -v nvidia-smi >/dev/null 2>&1; then
            echo "  📊 Current VRAM usage:"
            nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits | awk '{printf "    Used: %.2f GB / Total: %.2f GB\n", $1/1024, $2/1024}'
        fi
        
        if [ -f "$pid_file" ]; then
            rm -f "$pid_file"
        fi
        
        echo "  🧹 Cleaning up after process crash..."
        cleanup_port $COMFYUI_PORT
        
        echo "  ⏳ Waiting for port to be fully released (TIME_WAIT state)..."
        if ! wait_for_port_free $COMFYUI_PORT 15; then
            echo "  ⚠️  Port still appears in use, forcing additional cleanup..."
            lsof -ti:$COMFYUI_PORT | xargs -r kill -9 2>/dev/null || true
            sleep 5
            cleanup_port $COMFYUI_PORT
        fi
        
        restart_count=$((restart_count + 1))
        echo $restart_count > "$restart_file"
        echo "  🔄 Restarting ComfyUI..."
        sleep 5
    else
        if ps -p $pid > /dev/null 2>&1; then
            echo "  🧹 Killing failed ComfyUI process $pid..."
            kill -9 $pid 2>/dev/null || true
            sleep 3
        fi
        
        echo "  🧹 Cleaning up port after failed start..."
        cleanup_port $COMFYUI_PORT
        
        echo "  ⏳ Waiting for port to be fully released..."
        wait_for_port_free $COMFYUI_PORT 10 || true
        
        if command -v dmesg >/dev/null 2>&1; then
            echo "  🔍 Checking system logs for OOM killer..."
            dmesg | tail -20 | grep -i "oom\|killed.*$pid" | tail -5 || echo "  (No OOM messages found)"
        fi
        
        if [ -f "$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.log" ]; then
            echo "  📋 Last 50 lines of log:"
            tail -50 "$SCRIPT_DIR/comfyui_${COMFYUI_PORT}.log" | sed 's/^/    /'
        fi
        
        if command -v nvidia-smi >/dev/null 2>&1; then
            echo "  📊 Current VRAM usage:"
            nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits | awk '{printf "    Used: %.2f GB / Total: %.2f GB\n", $1/1024, $2/1024}'
        fi
        
        restart_count=$((restart_count + 1))
        echo $restart_count > "$restart_file"
        echo "  ❌ ComfyUI failed to start properly (process or port check failed)"
        sleep 5
    fi
done
COMFYUI_SERVER_EOF

    sed -i "s|__SCRIPT_DIR__|$SCRIPT_DIR|g" "$script_path"
    sed -i "s|__COMFYUI_PORT__|$port|g" "$script_path"
    sed -i "s|__ROOT_DIR__|$ROOT_DIR|g" "$script_path"
    chmod +x "$script_path"
}

create_comfyui_worker_script() {
    local script_path="$1"
    local port="$2"
    local queue_names_str="$3"
    
    cat > "$script_path" << 'COMFYUI_WORKER_EOF'
#!/bin/bash
set -e
SCRIPT_DIR="__SCRIPT_DIR__"
COMFYUI_PORT="__COMFYUI_PORT__"
QUEUE_NAMES_STR="__QUEUE_NAMES_STR__"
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
COMFYUI_WORKER_EOF

    sed -i "s|__SCRIPT_DIR__|$SCRIPT_DIR|g" "$script_path"
    sed -i "s|__COMFYUI_PORT__|$port|g" "$script_path"
    sed -i "s|__QUEUE_NAMES_STR__|$queue_names_str|g" "$script_path"
    chmod +x "$script_path"
}

start_services_in_separate_terminals() {
    local comfyui_server_script="$ROOT_DIR/.ComfyUI_Server_runner.sh"
    local comfyui_worker_script="$ROOT_DIR/.ComfyUI_Pod_Worker_runner.sh"
    local queue_names_str=$(IFS=','; echo "${QUEUE_NAMES[*]}")
    
    create_comfyui_server_script "$comfyui_server_script" "$COMFYUI_PORT"
    create_comfyui_worker_script "$comfyui_worker_script" "$COMFYUI_PORT" "$queue_names_str"
    
    echo "🎨 [COMFYUI] Launching ComfyUI server in new terminal window..."
    launch_in_terminal "ComfyUI Server" "$comfyui_server_script"
    echo "   ✅ ComfyUI Server terminal window opened"
    sleep 3
    
    echo "👷 [WORKER] Launching pod worker in new terminal window..."
    launch_in_terminal "ComfyUI Pod Worker" "$comfyui_worker_script"
    echo "   ✅ ComfyUI Pod Worker terminal window opened"
    
    echo ""
    echo "=== Services launched in separate terminal windows ==="
    echo "  🎨 ComfyUI Server - Check the 'ComfyUI Server' terminal window"
    echo "  👷 Pod Worker - Check the 'ComfyUI Pod Worker' terminal window"
    echo ""
    echo "Services configuration:"
    echo "  - ComfyUI (port $COMFYUI_PORT) <-> Workers -> queues: ${QUEUE_NAMES[*]}"
    echo ""
    echo "💡 Each service is running in its own terminal window"
    echo "💡 If using tmux, attach to sessions with: tmux attach -t <session_name>"
    echo ""
}

main() {
    parse_arguments "$@"
    
    load_vram_config
    
    echo "📋 [CONFIG] ComfyUI Worker Configuration:"
    echo "  🎨 ComfyUI: enabled"
    echo "  📋 Queue Names: ${QUEUE_NAMES[*]}"
    echo "  🔌 ComfyUI Port: $COMFYUI_PORT"
    if [ "$USE_SAGE_ATTENTION" = "true" ]; then
        echo "  ⚡ SageAttention: enabled"
    else
        echo "  ⚡ SageAttention: disabled"
    fi
    echo ""
    
    validate_environment
    
    check_and_cleanup_existing_instances
    
    if [ -d "$SCRIPT_DIR/ComfyUI/custom_nodes/ComfyUI-RadialAttn" ]; then
        echo "⚠️  Disabling ComfyUI-RadialAttn (missing sparse_sageattn dependency)..."
        if mv "$SCRIPT_DIR/ComfyUI/custom_nodes/ComfyUI-RadialAttn" "$SCRIPT_DIR/ComfyUI/custom_nodes/ComfyUI-RadialAttn.disabled" 2>/dev/null; then
            echo "  ✅ Successfully disabled ComfyUI-RadialAttn"
        else
            echo "  ⚠️  Could not disable ComfyUI-RadialAttn, trying alternative method..."
            if [ -f "$SCRIPT_DIR/ComfyUI/custom_nodes/ComfyUI-RadialAttn/__init__.py" ]; then
                mv "$SCRIPT_DIR/ComfyUI/custom_nodes/ComfyUI-RadialAttn/__init__.py" "$SCRIPT_DIR/ComfyUI/custom_nodes/ComfyUI-RadialAttn/__init__.py.disabled" 2>/dev/null || true
            fi
        fi
    elif [ -d "$SCRIPT_DIR/ComfyUI/custom_nodes/ComfyUI-RadialAttn.disabled" ]; then
        echo "  ✓ ComfyUI-RadialAttn is already disabled"
    fi
    
    install_custom_nodes_and_models
    
    LAUNCH_IN_SEPARATE_TERMINALS="${LAUNCH_IN_SEPARATE_TERMINALS:-false}"
    
    if [ "$LAUNCH_IN_SEPARATE_TERMINALS" != "true" ]; then
        start_comfyui_server_inline "$COMFYUI_PORT"
    else
        start_services_in_separate_terminals
    fi
}

main "$@"

