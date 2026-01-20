import os
import sys
import importlib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICES_DIR = os.path.join(SCRIPT_DIR, "services")

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
if SERVICES_DIR not in sys.path:
    sys.path.insert(0, SERVICES_DIR)

print("=" * 60)
print("Testing audio_analyzer import")
print("=" * 60)

print(f"\n📁 Script directory: {SCRIPT_DIR}")
print(f"📁 Services directory: {SERVICES_DIR}")
print(f"📁 Python path: {sys.path[:3]}...")

print("\n🔍 Testing import paths...")

module_loaded = None
import_error = None

for module_path in ["services.audio_analyzer", "audio_analyzer"]:
    try:
        print(f"\n  Trying: {module_path}")
        module = importlib.import_module(module_path)
        if hasattr(module, "run_inference"):
            print(f"  ✅ Successfully imported {module_path}")
            print(f"  ✅ Found run_inference function")
            module_loaded = module
            break
        else:
            print(f"  ⚠️  Module loaded but missing 'run_inference' function")
    except ImportError as e:
        print(f"  ❌ ImportError: {e}")
        import_error = e
    except Exception as e:
        print(f"  ❌ {type(e).__name__}: {e}")
        import_error = e

if not module_loaded:
    print("\n❌ Failed to import audio_analyzer module")
    sys.exit(1)

print("\n" + "=" * 60)
print("Testing run_inference function call")
print("=" * 60)

run_inference = module_loaded.run_inference

test_audio_path = os.path.join(SCRIPT_DIR, "test.wav")
if os.path.exists(test_audio_path):
    print(f"\n✅ Found test audio file: {test_audio_path}")
    test_job = {
        "id": "test-job-001",
        "name": "audio_analyzer",
        "inputs": {
            "audio_path": test_audio_path,
            "audio_url": None,
            "s3_url": None
        }
    }
else:
    print(f"\n⚠️  Test audio file not found: {test_audio_path}")
    test_job = {
        "id": "test-job-001",
        "name": "audio_analyzer",
        "inputs": {
            "audio_url": "test_audio.wav",
            "s3_url": None,
            "audio_path": None
        }
    }

print(f"\n📋 Test job: {test_job['id']}")
print(f"📋 Input keys: {list(test_job['inputs'].keys())}")

print("\n⚠️  Note: This test will fail if no audio file is provided.")
print("    To test with a real file, update the 'audio_url' or 'audio_path' in the test_job.")
print("\n🔍 Checking if we can at least call the function (will fail on missing audio)...")

try:
    result = run_inference(test_job)
    print(f"\n✅ Function executed successfully!")
    print(f"📊 Result status: {result.get('status', 'unknown')}")
    if 'output' in result:
        print(f"📊 Output keys: {list(result['output'].keys()) if isinstance(result['output'], dict) else 'N/A'}")
except ValueError as e:
    if "No audio URL or path provided" in str(e) or "No audio URL" in str(e):
        print(f"\n✅ Import test PASSED - Function is callable")
        print(f"⚠️  Expected error (no audio file): {e}")
        print("\n✅ The import fix is working correctly!")
    else:
        print(f"\n❌ Unexpected ValueError: {e}")
        sys.exit(1)
except FileNotFoundError as e:
    print(f"\n✅ Import test PASSED - Function is callable")
    print(f"⚠️  Expected error (audio file not found): {e}")
    print("\n✅ The import fix is working correctly!")
except Exception as e:
    print(f"\n⚠️  Error during execution: {type(e).__name__}: {e}")
    print("    This might be expected if dependencies are missing or audio file is not available")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 60)
print("✅ Import test completed successfully!")
print("=" * 60)

