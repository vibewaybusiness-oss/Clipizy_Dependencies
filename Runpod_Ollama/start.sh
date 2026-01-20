#!/bin/bash

set -e
set -o pipefail

echo "🚀 [STARTUP] Initializing Pod Worker (Local Test Mode)..."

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
    export_vram_env "ollama"
    if [ -n "$WORKER_VRAM_GB" ]; then
        echo "📊 [VRAM] Ollama VRAM allocation: ${WORKER_VRAM_GB}GB"
        export OLLAMA_VRAM_GB="$WORKER_VRAM_GB"
        if [ "$WORKER_VRAM_GB" != "elastic" ] && [ "$WORKER_VRAM_GB" != "0" ]; then
            export OLLAMA_NUM_GPU=1
            export OLLAMA_GPU_LAYERS=35
        else
            export OLLAMA_NUM_GPU=0
            export OLLAMA_GPU_LAYERS=0
            echo "📊 [CONFIG] Ollama running in CPU-only mode (no GPU)"
        fi
    fi
fi

export BACKEND_URL="${BACKEND_URL:-http://localhost:8000}"
export WORKFLOW_API_KEY="${WORKFLOW_API_KEY:-local-test-key}"
export POD_ID="${POD_ID:-local-pod-test}"
export MAX_CONCURRENCY="${MAX_CONCURRENCY:-1}"
export POLL_INTERVAL="${POLL_INTERVAL:-2.0}"
export HEALTH_CHECK_INTERVAL="${HEALTH_CHECK_INTERVAL:-15.0}"
export SETTINGS_FILE="${SETTINGS_FILE:-$SCRIPT_DIR/settings.json}"
export OLLAMA_BASE_PORT="${OLLAMA_BASE_PORT:-11434}"
export OLLAMA_MODEL="${OLLAMA_MODEL:-qwen3:4b}"
export ENABLE_JOB_CLAIMING="${ENABLE_JOB_CLAIMING:-false}"

echo "🔧 [INIT] Checking Ollama setup..."
OLLAMA_BIN=""
OLLAMA_FOUND_HOME=""

LOCAL_OLLAMA_HOME="${SCRIPT_DIR}/ollama"
if [ -d "$LOCAL_OLLAMA_HOME" ] && [ -f "$LOCAL_OLLAMA_HOME/bin/ollama" ]; then
    OLLAMA_BIN="$LOCAL_OLLAMA_HOME/bin/ollama"
    OLLAMA_FOUND_HOME="$LOCAL_OLLAMA_HOME"
    export OLLAMA_HOME="$OLLAMA_FOUND_HOME"
    export PATH="$LOCAL_OLLAMA_HOME/bin:$PATH"
    mkdir -p "$OLLAMA_FOUND_HOME/models"
    echo "✅ Ollama found in current directory at: $OLLAMA_BIN"
elif command -v ollama >/dev/null 2>&1; then
    OLLAMA_BIN=$(command -v ollama)
    OLLAMA_DIR=$(dirname "$OLLAMA_BIN")
    echo "✅ Ollama found in PATH at: $OLLAMA_BIN"
    
    if [ -d "$OLLAMA_HOME" ]; then
        OLLAMA_FOUND_HOME="$OLLAMA_HOME"
        echo "   Using OLLAMA_HOME: $OLLAMA_FOUND_HOME"
        mkdir -p "$OLLAMA_FOUND_HOME/models"
    else
        OLLAMA_FOUND_HOME="$HOME/.ollama"
        if [ ! -d "$OLLAMA_FOUND_HOME" ]; then
            mkdir -p "$OLLAMA_FOUND_HOME/models"
        fi
        echo "   Using default Ollama home: $OLLAMA_FOUND_HOME"
        export OLLAMA_HOME="$OLLAMA_FOUND_HOME"
    fi
elif [ -n "$OLLAMA_HOME" ] && [ -d "$OLLAMA_HOME" ] && [ -f "$OLLAMA_HOME/bin/ollama" ]; then
    OLLAMA_BIN="$OLLAMA_HOME/bin/ollama"
    OLLAMA_FOUND_HOME="$OLLAMA_HOME"
    echo "✅ Ollama found at $OLLAMA_HOME"
    export PATH="$OLLAMA_HOME/bin:$PATH"
    mkdir -p "$OLLAMA_HOME/models"
else
    export OLLAMA_HOME="${OLLAMA_HOME:-$HOME/ollama}"
    echo "⚠️  Ollama not found"
    echo "   Run setup-text-generator.sh to install Ollama in the current directory"
    echo "   Or install Ollama manually: https://ollama.ai"
    echo "   Or set OLLAMA_HOME environment variable"
fi

if [ -n "$OLLAMA_BIN" ]; then
    export OLLAMA_HOME="${OLLAMA_FOUND_HOME:-$HOME/.ollama}"
    export PATH="$(dirname "$OLLAMA_BIN"):$PATH"
    echo "   Ollama binary: $OLLAMA_BIN"
    echo "   Ollama home: $OLLAMA_HOME"
    
    echo "📦 [MODEL] Managing Ollama models..."
    if command -v ollama >/dev/null 2>&1 || [ -n "$OLLAMA_BIN" ]; then
        if [ -n "$OLLAMA_BIN" ] && [ -f "$OLLAMA_BIN" ]; then
            OLLAMA_CMD="$OLLAMA_BIN"
        else
            OLLAMA_CMD="ollama"
        fi
        
        echo "   🗑️  Removing mistral:7b if it exists..."
        $OLLAMA_CMD rm mistral:7b 2>/dev/null || echo "   ℹ️  mistral:7b not found or already removed"
        
        echo "   📥 Preloading qwen3:4b model..."
        if $OLLAMA_CMD list 2>/dev/null | grep -q "qwen3:4b"; then
            echo "   ✅ qwen3:4b already exists locally"
        else
            echo "   ⬇️  Downloading qwen3:4b..."
            $OLLAMA_CMD pull qwen3:4b || echo "   ⚠️  Failed to pull qwen3:4b (may need to be pulled manually)"
        fi
    else
        echo "   ⚠️  Ollama command not available, skipping model management"
    fi
fi

echo "📋 [CONFIG] Environment Variables:"
echo "  BACKEND_URL=$BACKEND_URL"
echo "  POD_ID=$POD_ID"
echo "  MAX_CONCURRENCY=$MAX_CONCURRENCY"
echo "  OLLAMA_HOME=$OLLAMA_HOME"
echo "  OLLAMA_BASE_PORT=$OLLAMA_BASE_PORT"
echo "  OLLAMA_MODEL=$OLLAMA_MODEL"
echo "  SETTINGS_FILE=$SETTINGS_FILE"
if [ -n "$OLLAMA_VRAM_GB" ]; then
    echo "  OLLAMA_VRAM_GB=$OLLAMA_VRAM_GB"
fi

echo "📋 [INIT] Checking Python dependencies..."
if [ -f "$SCRIPT_DIR/requirements.txt" ]; then
    if [ -d "$SCRIPT_DIR/venv" ]; then
        echo "🔧 [INIT] Installing/updating dependencies from requirements.txt..."
        "$SCRIPT_DIR/venv/bin/pip" install -q -r "$SCRIPT_DIR/requirements.txt" || echo "⚠️  Failed to install some dependencies"
    else
        echo "⚠️  Virtual environment not found, skipping dependency installation"
    fi
fi

echo "📋 [INIT] Checking for existing workflows..."
if python3 -c "import image_generator" 2>/dev/null; then
    echo "🔧 [INIT] Preloading image generator model..."
    python3 -c "from image_generator import image_generator; print('[INIT] ✅ Image generator model loaded.')" || true
fi

if python3 -c "import sys; sys.path.insert(0, '$SCRIPT_DIR'); from services import text_generator; assert hasattr(text_generator, 'run_inference'), 'Missing run_inference function'" 2>/dev/null; then
    echo "✅ Text generator module available and ready"
    python3 -c "import sys; sys.path.insert(0, '$SCRIPT_DIR'); from services import text_generator; print(f'   - run_inference function: {callable(text_generator.run_inference)}')" 2>/dev/null || true
else
    echo "⚠️  Text generator module not found or incomplete"
    echo "   Make sure services/text_generator.py exists with a run_inference function"
    echo "   If dependencies are missing, run: pip install -r requirements.txt"
fi

echo "🧠 [WORKER] Starting pod worker loop..."

PID_FILE="$SCRIPT_DIR/ollama_worker.pid"
LOG_FILE="$SCRIPT_DIR/ollama_worker.log"
RESTART_FILE="$SCRIPT_DIR/ollama_worker.restarts"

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
        
        if [ -d "$SCRIPT_DIR/venv" ] && [ -f "$SCRIPT_DIR/venv/bin/python" ]; then
            PYTHON_BIN="$SCRIPT_DIR/venv/bin/python"
        else
            PYTHON_BIN="python3"
        fi
        
        $PYTHON_BIN -u "$SCRIPT_DIR/services/pod_worker.py" 2>&1 | (stdbuf -oL -eL tee -a "$LOG_FILE" 2>/dev/null || tee -a "$LOG_FILE") &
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