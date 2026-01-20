#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR="$SCRIPT_DIR/venv"

if [ ! -d "$VENV_DIR" ]; then
    echo "❌ Virtual environment not found at $VENV_DIR"
    echo "   Run ./setup.sh first to create the environment"
    exit 1
fi

echo "🔧 Activating virtual environment..."
source "$VENV_DIR/bin/activate"

echo "🧪 Running test..."
python3 test_direct_call.py

