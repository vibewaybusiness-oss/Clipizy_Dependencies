#!/usr/bin/env python3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import services.audio_analyzer
    print("✅ SUCCESS: Imported services.audio_analyzer")
    if hasattr(services.audio_analyzer, 'run_inference'):
        print("✅ SUCCESS: Found run_inference function")
        print("\n✅ Import fix is working correctly!")
        sys.exit(0)
    else:
        print("❌ ERROR: Missing run_inference function")
        sys.exit(1)
except ImportError as e:
    print(f"❌ IMPORT ERROR: {e}")
    sys.exit(1)
except Exception as e:
    print(f"❌ ERROR: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

