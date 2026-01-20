#!/bin/bash

set -e
set -o pipefail

IMAGE_GENERATION=true
VIDEO_GENERATION=true
USE_SAGE_ATTENTION=false

while [[ $# -gt 0 ]]; do
    case $1 in
        --image-generation)
            if [[ "$2" == "true" || "$2" == "false" ]]; then
                IMAGE_GENERATION="$2"
                shift 2
            else
                IMAGE_GENERATION=true
                shift
            fi
            ;;
        --video-generation)
            if [[ "$2" == "true" || "$2" == "false" ]]; then
                VIDEO_GENERATION="$2"
                shift 2
            else
                VIDEO_GENERATION=true
                shift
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
            echo "  --image-generation [true|false]  Enable/disable image generation (default: true)"
            echo "  --video-generation [true|false]   Enable/disable video generation (default: true)"
            echo "  --use-sage-attention            Enable SageAttention optimization for ComfyUI"
            echo "  --help, -h                      Show this help message"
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

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ -f "$SCRIPT_DIR/.env" ]; then
    echo "📋 [INIT] Loading environment variables from $SCRIPT_DIR/.env"
    set -a
    source "$SCRIPT_DIR/.env"
    set +a
    echo "✅ Environment variables loaded"
fi

export ENABLE_IMAGE_GENERATION="$IMAGE_GENERATION"
export ENABLE_VIDEO_GENERATION="$VIDEO_GENERATION"

echo "🚀 [STARTUP] Starting all services in independent terminal windows..."
echo ""
echo "📋 [CONFIG] Generation Settings:"
echo "  🖼️  Image Generation: $IMAGE_GENERATION"
echo "  🎬 Video Generation: $VIDEO_GENERATION"
if [ "$USE_SAGE_ATTENTION" = "true" ]; then
    echo "  ⚡ SageAttention: enabled"
fi
echo ""

ANALYZER_DIR="$SCRIPT_DIR/Runpod_Analyzer"
COMFYUI_DIR="$SCRIPT_DIR/Runpod_Comfyui"
VIDEOMAKER_DIR="$SCRIPT_DIR/Videomaker"
OLLAMA_DIR="$SCRIPT_DIR/Runpod_Ollama"

WSL_DISTRO_NAME=""
if [ -f "/mnt/c/Windows/System32/wsl.exe" ]; then
    WSL_DISTRO_NAME=$(wsl.exe --list --verbose 2>/dev/null | grep -E '^\s*\*' | awk '{print $2}' | head -1 || echo "")
fi
if [ -z "$WSL_DISTRO_NAME" ]; then
    WSL_DISTRO_NAME="Ubuntu-20.04"
fi

launch_in_terminal() {
    local title="$1"
    local command="$2"
    local session_name=$(echo "$title" | tr ' ' '_' | tr -cd '[:alnum:]_')
    local temp_script="$SCRIPT_DIR/.${session_name}_runner.sh"
    
    cat > "$temp_script" << EOF
#!/bin/bash
cd '$SCRIPT_DIR'
$command
EOF
    chmod +x "$temp_script"
    
    if [ -f "/mnt/c/Users/$USER/AppData/Local/Microsoft/WindowsApps/wt.exe" ] || [ -f "/mnt/c/Windows/System32/wt.exe" ]; then
        wt.exe -w 0 new-tab --title "$title" wsl.exe -d "$WSL_DISTRO_NAME" bash -c "'$temp_script'; echo ''; echo 'Service stopped. Press any key to close...'; read -n 1" 2>/dev/null &
        sleep 1
    elif command -v gnome-terminal >/dev/null 2>&1 && [ -n "$DISPLAY" ]; then
        gnome-terminal --title="$title" -- bash -c "'$temp_script'; echo ''; echo 'Press any key to close...'; read -n 1" 2>/dev/null &
    elif command -v xterm >/dev/null 2>&1 && [ -n "$DISPLAY" ]; then
        xterm -T "$title" -e bash -c "'$temp_script'; echo ''; echo 'Press any key to close...'; read -n 1" 2>/dev/null &
    elif command -v tmux >/dev/null 2>&1; then
        tmux new-session -d -s "$session_name" bash -c "'$temp_script'" 2>/dev/null
        echo "   ℹ️  Started in tmux session: $session_name"
        echo "   💡 Attach with: tmux attach -t $session_name"
    else
        echo "   ⚠️  No terminal emulator found, running in background"
        bash "$temp_script" > "$SCRIPT_DIR/${session_name}.log" 2>&1 &
    fi
}

cleanup() {
    echo ""
    echo "🛑 [SHUTDOWN] Stopping all services..."
    
    pkill -f "services/pod_worker.py" 2>/dev/null || true
    pkill -f "pod_worker.py" 2>/dev/null || true
    pkill -f "orchestrator.py" 2>/dev/null || true
    pkill -f "main.py.*8188" 2>/dev/null || true
    pkill -f "ollama serve" 2>/dev/null || true
    
    lsof -ti:8311 | xargs -r kill -9 2>/dev/null || true
    lsof -ti:8188 | xargs -r kill -9 2>/dev/null || true
    lsof -ti:11434 | xargs -r kill -9 2>/dev/null || true
    
    if command -v tmux >/dev/null 2>&1; then
        tmux kill-session -t "Audio_Analyzer" 2>/dev/null || true
        tmux kill-session -t "ComfyUI_Workers" 2>/dev/null || true
        tmux kill-session -t "Video_Maker" 2>/dev/null || true
        tmux kill-session -t "Ollama_Worker" 2>/dev/null || true
    fi
    
    rm -f "$SCRIPT_DIR"/._*_runner.sh 2>/dev/null || true
    
    sleep 2
    echo "✅ All services stopped"
    exit 0
}

trap cleanup INT TERM EXIT

if [ -f "$ANALYZER_DIR/start.sh" ]; then
    echo "🎵 [ANALYZER] Starting Audio Analyzer in new terminal window..."
    if [ -d "$ANALYZER_DIR/venv" ]; then
        ANALYZER_CMD="cd '$ANALYZER_DIR' && source venv/bin/activate && bash start.sh"
    else
        ANALYZER_CMD="cd '$ANALYZER_DIR' && bash start.sh"
    fi
    launch_in_terminal "Audio Analyzer" "$ANALYZER_CMD"
    echo "   ✅ Audio Analyzer terminal window opened"
    sleep 2
else
    echo "   ⚠️  Analyzer start.sh not found"
fi

if [ -f "$COMFYUI_DIR/start.sh" ]; then
    if [ "$IMAGE_GENERATION" = "true" ] || [ "$VIDEO_GENERATION" = "true" ]; then
        QUEUE_ARGS=""
        QUEUE_LIST=""
        if [ "$IMAGE_GENERATION" = "true" ]; then
            QUEUE_ARGS="$QUEUE_ARGS --queue image_generator"
            QUEUE_LIST="${QUEUE_LIST}image_generator "
        fi
        if [ "$VIDEO_GENERATION" = "true" ]; then
            QUEUE_ARGS="$QUEUE_ARGS --queue video_generator"
            QUEUE_LIST="${QUEUE_LIST}video_generator "
        fi
        
        echo "🎨 [COMFYUI] Starting ComfyUI with queues: ${QUEUE_LIST}(port 8188)..."
        COMFYUI_EXTRA_ARGS=""
        if [ "$USE_SAGE_ATTENTION" = "true" ]; then
            COMFYUI_EXTRA_ARGS="--use-sage-attention"
        fi
        if [ -d "$COMFYUI_DIR/venv" ]; then
            COMFYUI_CMD="cd '$COMFYUI_DIR' && source venv/bin/activate && LAUNCH_IN_SEPARATE_TERMINALS=true bash start.sh $QUEUE_ARGS --port 8188 $COMFYUI_EXTRA_ARGS"
        else
            COMFYUI_CMD="cd '$COMFYUI_DIR' && LAUNCH_IN_SEPARATE_TERMINALS=true bash start.sh $QUEUE_ARGS --port 8188 $COMFYUI_EXTRA_ARGS"
        fi
        launch_in_terminal "ComfyUI Workers" "$COMFYUI_CMD"
        echo "   ✅ ComfyUI Workers terminal window opened"
        sleep 2
    else
        echo "   ⏭️  Skipping ComfyUI (both image and video generation disabled)"
    fi
else
    echo "   ⚠️  ComfyUI start.sh not found"
fi

if [ -d "$VIDEOMAKER_DIR" ] && [ -f "$VIDEOMAKER_DIR/orchestrator.py" ]; then
    echo "🎬 [VIDEOMAKER] Starting Video Maker orchestrator in new terminal window..."
    
    if [ -f "$VIDEOMAKER_DIR/start_orchestrator.sh" ]; then
        VIDEOMAKER_CMD="cd '$VIDEOMAKER_DIR' && bash start_orchestrator.sh"
    else
        if [ -d "$VIDEOMAKER_DIR/venv" ] && [ -f "$VIDEOMAKER_DIR/venv/bin/python" ]; then
            PYTHON_BIN="$VIDEOMAKER_DIR/venv/bin/python"
            if ! $PYTHON_BIN -c "import torch" 2>/dev/null; then
                echo "   ⚠️  torch not found in venv, installing dependencies..."
                $PYTHON_BIN -m pip install -q -r "$VIDEOMAKER_DIR/requirements.txt" || {
                    echo "   ❌ Failed to install dependencies"
                    PYTHON_BIN="python3"
                }
            fi
        else
            PYTHON_BIN="python3"
        fi
        VIDEOMAKER_CMD="cd '$VIDEOMAKER_DIR' && $PYTHON_BIN orchestrator.py"
    fi
    
    launch_in_terminal "Video Maker" "$VIDEOMAKER_CMD"
    echo "   ✅ Video Maker terminal window opened"
    sleep 2
else
    echo "   ⚠️  Videomaker orchestrator.py not found"
fi

if [ -f "$OLLAMA_DIR/start.sh" ]; then
    echo "🧠 [OLLAMA] Starting Ollama worker in new terminal window..."
    if [ -d "$OLLAMA_DIR/venv" ]; then
        OLLAMA_CMD="cd '$OLLAMA_DIR' && source venv/bin/activate && bash start.sh"
    else
        OLLAMA_CMD="cd '$OLLAMA_DIR' && bash start.sh"
    fi
    launch_in_terminal "Ollama Worker" "$OLLAMA_CMD"
    echo "   ✅ Ollama Worker terminal window opened"
    sleep 2
else
    echo "   ⚠️  Ollama start.sh not found"
fi

echo ""
echo "=== All services started in independent terminal windows ==="
echo ""
echo "📋 Services running:"
echo "  🎵 Audio Analyzer - Check the 'Audio Analyzer' terminal window"
if [ "$IMAGE_GENERATION" = "true" ] || [ "$VIDEO_GENERATION" = "true" ]; then
    echo "  🎨 ComfyUI Workers - Check the 'ComfyUI Workers' terminal window"
    if [ "$IMAGE_GENERATION" = "true" ]; then
        echo "    🖼️  Image Generation: $IMAGE_GENERATION (queue: image_generator)"
    fi
    if [ "$VIDEO_GENERATION" = "true" ]; then
        echo "    🎬 Video Generation: $VIDEO_GENERATION (queue: video_generator)"
    fi
fi
echo "  🎬 Video Maker - Check the 'Video Maker' terminal window"
echo "  🧠 Ollama Worker - Check the 'Ollama Worker' terminal window"
echo ""
echo "💡 Each service is running in its own terminal window with logs displayed"
echo "💡 If using tmux, attach to sessions with: tmux attach -t <session_name>"
echo ""
echo "Press Ctrl+C in this window to stop all services"
echo ""

sleep 5

echo "🔍 [STATUS] Checking if services are running..."
SERVICES_RUNNING=0

if pgrep -f "Runpod_Analyzer.*pod_worker.py" > /dev/null 2>&1 || pgrep -f "Runpod_Analyzer/services/pod_worker.py" > /dev/null 2>&1; then
    echo "   ✅ Audio Analyzer worker is running"
    SERVICES_RUNNING=$((SERVICES_RUNNING + 1))
else
    echo "   ⚠️  Audio Analyzer worker not detected (may still be starting)"
fi

    COMFYUI_RUNNING=false
    if [ "$IMAGE_GENERATION" = "true" ] || [ "$VIDEO_GENERATION" = "true" ]; then
        if pgrep -f "main.py.*8188" > /dev/null 2>&1 || pgrep -f "pod_worker.py" > /dev/null 2>&1; then
            COMFYUI_RUNNING=true
        fi
    fi
if [ "$COMFYUI_RUNNING" = "true" ]; then
    echo "   ✅ ComfyUI services are running"
    SERVICES_RUNNING=$((SERVICES_RUNNING + 1))
else
    if [ "$IMAGE_GENERATION" = "true" ] || [ "$VIDEO_GENERATION" = "true" ]; then
        echo "   ⚠️  ComfyUI services not detected (may still be starting)"
    fi
fi

if pgrep -f "orchestrator.py" > /dev/null 2>&1; then
    echo "   ✅ Video Maker orchestrator is running"
    SERVICES_RUNNING=$((SERVICES_RUNNING + 1))
else
    echo "   ⚠️  Video Maker orchestrator not detected (may still be starting)"
fi

if pgrep -f "Runpod_Ollama.*pod_worker.py" > /dev/null 2>&1 || pgrep -f "Runpod_Ollama/services/pod_worker.py" > /dev/null 2>&1; then
    echo "   ✅ Ollama worker is running"
    SERVICES_RUNNING=$((SERVICES_RUNNING + 1))
else
    echo "   ⚠️  Ollama worker not detected (may still be starting)"
fi

echo ""
if [ $SERVICES_RUNNING -gt 0 ]; then
    echo "✅ Detected $SERVICES_RUNNING service(s) running"
else
    echo "ℹ️  Services may still be initializing. Check the terminal windows for status."
fi
echo ""
echo "📊 Monitoring services... (Press Ctrl+C to stop all)"
echo ""

MONITOR_INTERVAL=30
START_TIME=$(date +%s)

while true; do
    sleep $MONITOR_INTERVAL
    
    CURRENT_TIME=$(date +%s)
    UPTIME=$((CURRENT_TIME - START_TIME))
    MINUTES=$((UPTIME / 60))
    SECONDS=$((UPTIME % 60))
    
    RUNNING_COUNT=0
    if pgrep -f "Runpod_Analyzer.*pod_worker.py" > /dev/null 2>&1 || pgrep -f "Runpod_Analyzer/services/pod_worker.py" > /dev/null 2>&1; then
        RUNNING_COUNT=$((RUNNING_COUNT + 1))
    fi
    COMFYUI_DETECTED=false
    if [ "$IMAGE_GENERATION" = "true" ] || [ "$VIDEO_GENERATION" = "true" ]; then
        if pgrep -f "main.py.*8188" > /dev/null 2>&1 || pgrep -f "pod_worker.py" > /dev/null 2>&1; then
            COMFYUI_DETECTED=true
        fi
    fi
    if [ "$COMFYUI_DETECTED" = "true" ]; then
        RUNNING_COUNT=$((RUNNING_COUNT + 1))
    fi
    if pgrep -f "orchestrator.py" > /dev/null 2>&1; then
        RUNNING_COUNT=$((RUNNING_COUNT + 1))
    fi
    if pgrep -f "Runpod_Ollama.*pod_worker.py" > /dev/null 2>&1 || pgrep -f "Runpod_Ollama/services/pod_worker.py" > /dev/null 2>&1; then
        RUNNING_COUNT=$((RUNNING_COUNT + 1))
    fi
    
    if [ $RUNNING_COUNT -gt 0 ]; then
        echo "[$(date +%H:%M:%S)] ✅ $RUNNING_COUNT service(s) running (uptime: ${MINUTES}m ${SECONDS}s)"
    else
        echo "[$(date +%H:%M:%S)] ⚠️  No services detected (may have stopped or still initializing)"
    fi
done

