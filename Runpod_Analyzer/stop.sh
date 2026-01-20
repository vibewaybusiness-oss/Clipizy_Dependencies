#!/bin/bash

set -e

echo "🛑 [SHUTDOWN] Stopping Audio Analyzer services..."

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

API_PORT="${API_PORT:-8311}"

STOPPED=0

echo "🔍 [CLEANUP] Finding running processes..."

POD_WORKER_PIDS=$(pgrep -f "services/pod_worker.py" || true)
if [ -n "$POD_WORKER_PIDS" ]; then
    echo "   Found pod_worker processes: $POD_WORKER_PIDS"
    for pid in $POD_WORKER_PIDS; do
        echo "   Stopping pod_worker (PID: $pid)..."
        kill -TERM "$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null || true
        STOPPED=$((STOPPED + 1))
    done
    sleep 2
    echo "   ✅ Pod worker processes stopped"
else
    echo "   ✓ No pod_worker processes found"
fi

PYTHON_POD_WORKER=$(pgrep -f "python.*pod_worker" || true)
if [ -n "$PYTHON_POD_WORKER" ]; then
    echo "   Found Python pod_worker processes: $PYTHON_POD_WORKER"
    for pid in $PYTHON_POD_WORKER; do
        if ! echo "$POD_WORKER_PIDS" | grep -q "$pid"; then
            echo "   Stopping Python pod_worker (PID: $pid)..."
            kill -TERM "$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null || true
            STOPPED=$((STOPPED + 1))
        fi
    done
    sleep 1
fi

echo ""
echo "🔍 [CLEANUP] Checking port $API_PORT..."
PORT_PIDS=$(lsof -ti:$API_PORT 2>/dev/null || true)
if [ -n "$PORT_PIDS" ]; then
    echo "   Found processes on port $API_PORT: $PORT_PIDS"
    for pid in $PORT_PIDS; do
        echo "   Stopping process on port $API_PORT (PID: $pid)..."
        kill -TERM "$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null || true
        STOPPED=$((STOPPED + 1))
    done
    sleep 1
    echo "   ✅ Port $API_PORT cleared"
else
    echo "   ✓ Port $API_PORT is free"
fi

echo ""
echo "🔍 [CLEANUP] Checking for analyzer_service processes..."
ANALYZER_PIDS=$(pgrep -f "analyzer_service.py" || true)
if [ -n "$ANALYZER_PIDS" ]; then
    echo "   Found analyzer_service processes: $ANALYZER_PIDS"
    for pid in $ANALYZER_PIDS; do
        echo "   Stopping analyzer_service (PID: $pid)..."
        kill -TERM "$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null || true
        STOPPED=$((STOPPED + 1))
    done
    sleep 1
    echo "   ✅ Analyzer service processes stopped"
else
    echo "   ✓ No analyzer_service processes found"
fi

echo ""
if [ $STOPPED -gt 0 ]; then
    echo "✅ [SHUTDOWN] Stopped $STOPPED process(es)"
    echo "   Waiting for processes to fully terminate..."
    sleep 2
    
    FINAL_CHECK=$(pgrep -f "pod_worker\|analyzer_service" || true)
    if [ -n "$FINAL_CHECK" ]; then
        echo "   ⚠️  Some processes still running, force killing..."
        for pid in $FINAL_CHECK; do
            kill -9 "$pid" 2>/dev/null || true
        done
        sleep 1
    fi
    echo "   ✅ All processes terminated"
else
    echo "✅ [SHUTDOWN] No running processes found - already stopped"
fi

echo ""
echo "📋 [STATUS] Final check..."
REMAINING=$(pgrep -f "pod_worker\|analyzer_service" || true)
if [ -z "$REMAINING" ]; then
    echo "   ✅ All services stopped successfully"
    exit 0
else
    echo "   ⚠️  Warning: Some processes may still be running: $REMAINING"
    exit 1
fi





