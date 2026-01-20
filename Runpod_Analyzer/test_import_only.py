#!/usr/bin/env python3
import os
import sys
import importlib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICES_DIR = os.path.join(SCRIPT_DIR, "services")
VENV_DIR = os.path.join(SCRIPT_DIR, "venv")

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
if SERVICES_DIR not in sys.path:
    sys.path.insert(0, SERVICES_DIR)

if os.path.exists(VENV_DIR):
    for python_version in ["python3.10", "python3"]:
        venv_site_packages = os.path.join(VENV_DIR, "lib", python_version, "site-packages")
        if os.path.exists(venv_site_packages) and venv_site_packages not in sys.path:
            sys.path.insert(0, venv_site_packages)
            break

print("=" * 70)
print("AUDIO ANALYZER IMPORT TEST")
print("=" * 70)
print(f"\n📁 Script directory: {SCRIPT_DIR}")
print(f"📁 Virtual environment: {VENV_DIR} ({'✅ Found' if os.path.exists(VENV_DIR) else '❌ Not found'})")

print("\n" + "-" * 70)
print("STEP 1: Testing librosa import")
print("-" * 70)

try:
    import librosa
    print(f"✅ librosa imported")
    if hasattr(librosa, 'load'):
        print("✅ librosa.load available")
    else:
        print("❌ librosa.load NOT available")
        print("   This usually means librosa is not properly installed")
        print("   Try: source venv/bin/activate && pip install librosa soundfile")
        sys.exit(1)
except ImportError as e:
    print(f"❌ Failed to import librosa: {e}")
    print("\n💡 Solution:")
    print("   1. Activate the virtual environment:")
    print("      source venv/bin/activate")
    print("   2. Install librosa:")
    print("      pip install librosa soundfile")
    print("   3. Or run the setup script:")
    print("      ./setup.sh")
    sys.exit(1)

print("\n" + "-" * 70)
print("STEP 2: Testing services.audio_analyzer import")
print("-" * 70)

try:
    module = importlib.import_module("services.audio_analyzer")
    print("✅ Successfully imported services.audio_analyzer")
    
    if hasattr(module, "run_inference"):
        print("✅ Found run_inference function")
        print("\n✅ All imports successful!")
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

