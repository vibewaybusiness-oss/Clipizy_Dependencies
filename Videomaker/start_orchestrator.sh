#!/bin/bash

set -e
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PID_FILE="$SCRIPT_DIR/orchestrator.pid"
LOG_FILE="$SCRIPT_DIR/orchestrator.log"
RESTART_FILE="$SCRIPT_DIR/orchestrator.restarts"

if [ -d "$SCRIPT_DIR/venv" ] && [ -f "$SCRIPT_DIR/venv/bin/python" ]; then
    PYTHON_BIN="$SCRIPT_DIR/venv/bin/python"
    if ! $PYTHON_BIN -c "import torch" 2>/dev/null; then
        echo "   ⚠️  torch not found in venv, installing dependencies..."
        $PYTHON_BIN -m pip install -q -r "$SCRIPT_DIR/requirements.txt" || {
            echo "   ❌ Failed to install dependencies"
            PYTHON_BIN="python3"
        }
    fi
else
    PYTHON_BIN="python3"
fi

run_orchestrator_with_restart() {
    echo "0" > "$RESTART_FILE"
    local restart_count=0
    
    while true; do
        if [ $restart_count -gt 0 ]; then
            echo ""
            echo "⚠️  [RESTART] Restarting orchestrator... (attempt $restart_count)"
            sleep 5
        fi
        
        echo "🎬 [ORCHESTRATOR] Starting video maker orchestrator..."
        cd "$SCRIPT_DIR"
        
        $PYTHON_BIN -u orchestrator.py 2>&1 | (stdbuf -oL -eL tee -a "$LOG_FILE" 2>/dev/null || tee -a "$LOG_FILE") &
        local pid=$!
        echo $pid > "$PID_FILE"
        echo "  ✅ Orchestrator started with PID: $pid"
        
        sleep 10
        
        if ps -p $pid > /dev/null 2>&1; then
            echo "  ✅ Orchestrator is running"
            echo "0" > "$RESTART_FILE"
            wait $pid
            local exit_code=$?
            
            if [ $exit_code -eq 0 ]; then
                echo "  ℹ️  Orchestrator exited normally"
                break
            else
                echo "  ❌ Orchestrator exited with code $exit_code"
                if [ -f "$LOG_FILE" ]; then
                    echo "  Last 20 lines of log:"
                    tail -20 "$LOG_FILE" | sed 's/^/    /'
                fi
            fi
        else
            echo "  ❌ Orchestrator failed to start"
            if [ -f "$LOG_FILE" ]; then
                echo "  Last 20 lines of log:"
                tail -20 "$LOG_FILE" | sed 's/^/    /'
            fi
        fi
        
        restart_count=$((restart_count + 1))
        echo $restart_count > "$RESTART_FILE"
    done
}

monitor_orchestrator() {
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
            echo "⚠️  [MONITOR] Orchestrator (PID $pid) was killed, restarting... (attempt $restart_count)"
            
            cd "$SCRIPT_DIR"
            $PYTHON_BIN -u orchestrator.py 2>&1 | (stdbuf -oL -eL tee -a "$LOG_FILE" 2>/dev/null || tee -a "$LOG_FILE") &
            local new_pid=$!
            echo $new_pid > "$PID_FILE"
            echo "  ✅ Restarted orchestrator with PID: $new_pid"
            sleep 10
        fi
    done
}

run_orchestrator_with_restart &
ORCHESTRATOR_START_PID=$!

sleep 5

if [ -f "$PID_FILE" ]; then
    monitor_orchestrator &
    MONITOR_PID=$!
    
    trap "echo ''; echo 'Stopping services...'; kill $ORCHESTRATOR_START_PID $MONITOR_PID 2>/dev/null; [ -f $PID_FILE ] && kill \$(cat $PID_FILE) 2>/dev/null; exit" INT TERM
    wait $ORCHESTRATOR_START_PID
else
    echo "❌ Failed to start orchestrator"
    exit 1
fi

