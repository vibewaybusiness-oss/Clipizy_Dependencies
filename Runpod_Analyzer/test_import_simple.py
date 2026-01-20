#!/usr/bin/env python3
import os
import sys
import importlib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

print("Testing audio_analyzer import...")
print(f"Working directory: {SCRIPT_DIR}")

try:
    module = importlib.import_module("services.audio_analyzer")
    print("✅ Successfully imported services.audio_analyzer")
    
    if hasattr(module, "run_inference"):
        print("✅ Found run_inference function")
        print("\n✅ Import test PASSED!")
        sys.exit(0)
    else:
        print("❌ Module missing run_inference function")
        sys.exit(1)
except ImportError as e:
    print(f"❌ ImportError: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
except Exception as e:
    print(f"❌ Error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

