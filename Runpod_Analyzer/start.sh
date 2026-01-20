#!/bin/bash

set -e
set -o pipefail

echo "🚀 [STARTUP] Starting Audio Analyzer (Whisper + Music Classification)..."

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
if [ -f "$ROOT_DIR/.env" ]; then
    echo "📋 [INIT] Loading environment variables from $ROOT_DIR/.env"
    set -a
    source "$ROOT_DIR/.env"
    set +a
    echo "✅ Environment variables loaded"
fi

if [ -f "$ROOT_DIR/load_vram_settings.sh" ]; then
    source "$ROOT_DIR/load_vram_settings.sh"
    export_vram_env "analyzer"
    if [ -n "$WORKER_VRAM_GB" ]; then
        echo "📊 [VRAM] Analyzer VRAM allocation: ${WORKER_VRAM_GB}GB"
        export ANALYZER_VRAM_GB="$WORKER_VRAM_GB"
    fi
fi

VENV_DIR="$SCRIPT_DIR/venv"
MODEL_CACHE_DIR="$SCRIPT_DIR/model_cache"

WHISPER_MODEL="${WHISPER_MODEL:-openai/whisper-small}"
MUSIC_MODEL_TYPE="${MUSIC_MODEL_TYPE:-musicnn}"
API_PORT="${API_PORT:-8311}"
API_HOST="${API_HOST:-0.0.0.0}"

echo "🔧 [INIT] Checking virtual environment..."
if [ -d "$VENV_DIR" ]; then
    echo "✅ Virtual environment found"
    source "$VENV_DIR/bin/activate"
    echo "✅ Virtual environment activated"
else
    echo "❌ Virtual environment not found"
    echo "   Run setup.sh first to create the environment"
    exit 1
fi

echo "📋 [INIT] Checking Python dependencies..."
python3 -c "import torch; import whisper; print('✅ Core dependencies available')" || {
    echo "❌ Missing dependencies"
    echo "   Run setup.sh to install dependencies"
    exit 1
}

echo "📋 [INIT] Checking worker dependencies..."
python3 -c "import aiohttp; print('✅ Worker dependencies available')" || {
    echo "⚠️  Missing aiohttp, installing..."
    pip install -q aiohttp
    echo "✅ aiohttp installed"
}

if [ "$MUSIC_MODEL_TYPE" = "mert" ]; then
    python3 -c "from transformers import AutoModel; print('✅ MERT dependencies available')" || {
        echo "⚠️  MERT dependencies may be missing, but will try to install on first use"
    }
fi

echo "🧠 [MODEL] Configuration:"
echo "   Whisper model: $WHISPER_MODEL"
echo "   Music model: $MUSIC_MODEL_TYPE"
echo "   Model cache: $MODEL_CACHE_DIR"

if [ -d "$MODEL_CACHE_DIR" ]; then
    echo "   ✓ Model cache directory exists"
else
    mkdir -p "$MODEL_CACHE_DIR"
    echo "   ✓ Created model cache directory"
fi

echo "📊 [VRAM] VRAM Configuration:"
if [ -n "$ANALYZER_VRAM_GB" ]; then
    echo "   Configured VRAM limit: ${ANALYZER_VRAM_GB}GB (from vram_settings.json)"
else
    echo "   Estimated VRAM usage:"
    case "$WHISPER_MODEL" in
        *medium*)
            echo "   Whisper-medium: ~3.5-4.5 GB"
            ;;
        *small*)
            if [[ "$WHISPER_MODEL" == *"distil"* ]]; then
                echo "   Distil-Whisper-small: ~1 GB"
            else
                echo "   Whisper-small: ~1.3-2 GB"
            fi
            ;;
        *)
            echo "   Whisper model: varies by size"
            ;;
    esac
    
    case "$MUSIC_MODEL_TYPE" in
        musicnn)
            echo "   MusiCNN: <0.5 GB"
            ;;
        mert)
            echo "   MERT-95M: ~1-1.5 GB"
            ;;
    esac
fi

echo ""
echo "🛑 [CLEANUP] Checking for existing process on port $API_PORT..."
if lsof -ti:$API_PORT > /dev/null 2>&1; then
    echo "   Found process on port $API_PORT, shutting it down..."
    lsof -ti:$API_PORT | xargs kill -9 2>/dev/null || true
    sleep 2
    echo "   ✓ Port $API_PORT cleared"
else
    echo "   ✓ Port $API_PORT is available"
fi

echo ""
echo "🚀 [WORKER] Starting Pod Worker..."
echo "   This will poll the backend for audio analysis jobs"
echo ""

export WHISPER_MODEL="$WHISPER_MODEL"
export MUSIC_MODEL_TYPE="$MUSIC_MODEL_TYPE"
export MODEL_CACHE_DIR="$MODEL_CACHE_DIR"

JOBS_DIR="$SCRIPT_DIR/jobs"
mkdir -p "$JOBS_DIR"
echo "📁 Jobs directory: $JOBS_DIR"

PID_FILE="$SCRIPT_DIR/analyzer.pid"
LOG_FILE="$SCRIPT_DIR/analyzer.log"
RESTART_FILE="$SCRIPT_DIR/analyzer.restarts"

run_worker_with_restart() {
    echo "0" > "$RESTART_FILE"
    local restart_count=0
    
    while true; do
        if [ $restart_count -gt 0 ]; then
            echo ""
            echo "⚠️  [RESTART] Restarting pod worker... (attempt $restart_count)"
            sleep 5
        fi
        
        echo "📡 [WORKER] Starting pod worker..."
        cd "$SCRIPT_DIR"
        
        if [ -f "$SCRIPT_DIR/services/pod_worker.py" ]; then
            python3 -u "$SCRIPT_DIR/services/pod_worker.py" 2>&1 | (stdbuf -oL -eL tee -a "$LOG_FILE" 2>/dev/null || tee -a "$LOG_FILE") &
            local pid=$!
            echo $pid > "$PID_FILE"
            echo "  ✅ Pod worker started with PID: $pid"
            
            sleep 10
            
            if ps -p $pid > /dev/null 2>&1; then
                echo "  ✅ Pod worker is running"
                echo "0" > "$RESTART_FILE"
                wait $pid
                local exit_code=$?
                
                if [ $exit_code -eq 0 ]; then
                    echo "  ℹ️  Pod worker exited normally"
                    break
                else
                    echo "  ❌ Pod worker exited with code $exit_code"
                    if [ -f "$LOG_FILE" ]; then
                        echo "  Last 20 lines of log:"
                        tail -20 "$LOG_FILE" | sed 's/^/    /'
                    fi
                fi
            else
                echo "  ❌ Pod worker failed to start"
                if [ -f "$LOG_FILE" ]; then
                    echo "  Last 20 lines of log:"
                    tail -20 "$LOG_FILE" | sed 's/^/    /'
                fi
            fi
        else
            echo "❌ [ERROR] services/pod_worker.py not found!"
            exit 1
        fi
        
        restart_count=$((restart_count + 1))
        echo $restart_count > "$RESTART_FILE"
    done
}

monitor_worker() {
    while true; do
        sleep 30
        
        if [ ! -f "$PID_FILE" ]; then
            continue
        fi
        
        local pid=$(cat "$PID_FILE" 2>/dev/null)
        if [ -z "$pid" ]; then
            continue
        fi
        
        if ! ps -p $pid > /dev/null 2>&1; then
            local restart_count=$(cat "$RESTART_FILE" 2>/dev/null || echo "0")
            restart_count=$((restart_count + 1))
            echo $restart_count > "$RESTART_FILE"
            
            echo ""
            echo "⚠️  [MONITOR] Pod worker (PID $pid) was killed, restarting... (attempt $restart_count)"
            
            cd "$SCRIPT_DIR"
            python3 -u "$SCRIPT_DIR/services/pod_worker.py" 2>&1 | (stdbuf -oL -eL tee -a "$LOG_FILE" 2>/dev/null || tee -a "$LOG_FILE") &
            local new_pid=$!
            echo $new_pid > "$PID_FILE"
            echo "  ✅ Restarted pod worker with PID: $new_pid"
            sleep 10
        fi
    done
}

if [ -f "$SCRIPT_DIR/services/pod_worker.py" ]; then
    run_worker_with_restart &
    WORKER_START_PID=$!
    
    sleep 5
    
    if [ -f "$PID_FILE" ]; then
        monitor_worker &
        MONITOR_PID=$!
        
        trap "echo ''; echo 'Stopping services...'; kill $WORKER_START_PID $MONITOR_PID 2>/dev/null; [ -f $PID_FILE ] && kill \$(cat $PID_FILE) 2>/dev/null; exit" INT TERM
        wait $WORKER_START_PID
    else
        echo "❌ Failed to start pod worker"
        exit 1
    fi
else
    echo "❌ [ERROR] services/pod_worker.py not found!"
    exit 1
fi

