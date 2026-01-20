#!/bin/bash
set -e
SCRIPT_DIR="/root/Clipizy_Dependencies/Runpod_Comfyui"
COMFYUI_PORT="8188"
ROOT_DIR="/root/Clipizy_Dependencies"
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
