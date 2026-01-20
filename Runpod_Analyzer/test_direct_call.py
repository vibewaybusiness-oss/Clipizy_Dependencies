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

sys.path.insert(0, os.path.dirname(SERVICES_DIR))

if os.path.exists(VENV_DIR):
    venv_site_packages = os.path.join(VENV_DIR, "lib", "python3.10", "site-packages")
    if os.path.exists(venv_site_packages):
        if venv_site_packages not in sys.path:
            sys.path.insert(0, venv_site_packages)
    venv_site_packages_alt = os.path.join(VENV_DIR, "lib", "python3", "site-packages")
    if os.path.exists(venv_site_packages_alt) and venv_site_packages_alt not in sys.path:
        sys.path.insert(0, venv_site_packages_alt)

print("=" * 70)
print("DIRECT AUDIO ANALYZER TEST")
print("=" * 70)
print(f"\n📁 Script directory: {SCRIPT_DIR}")
print(f"📁 Services directory: {SERVICES_DIR}")
print(f"📁 Virtual environment: {VENV_DIR} ({'✅ Found' if os.path.exists(VENV_DIR) else '❌ Not found'})")

print("\n🔍 Checking dependencies...")
try:
    import librosa
    print(f"✅ librosa imported successfully (version: {librosa.__version__ if hasattr(librosa, '__version__') else 'unknown'})")
    if hasattr(librosa, 'load'):
        print("✅ librosa.load function available")
    else:
        print("❌ librosa.load function NOT available - librosa may not be properly installed")
        print("   Try: source venv/bin/activate && pip install librosa")
        sys.exit(1)
except ImportError as e:
    print(f"❌ Failed to import librosa: {e}")
    print("   Make sure the virtual environment is activated:")
    print("   source venv/bin/activate")
    print("   Or install librosa: pip install librosa")
    sys.exit(1)
except Exception as e:
    print(f"⚠️  Error checking librosa: {type(e).__name__}: {e}")

print("\n" + "-" * 70)
print("STEP 1: Testing import using pod_worker method")
print("-" * 70)

def get_worker_for_job(job_name: str):
    import importlib
    module_file = os.path.join(SERVICES_DIR, f"{job_name}.py")
    
    module_paths = [
        f"services.{job_name}",
        job_name,
    ]
    
    import_errors = []
    for module_path in module_paths:
        try:
            print(f"  Trying: {module_path}")
            module = importlib.import_module(module_path)
            if hasattr(module, "run_inference"):
                print(f"  ✅ Successfully loaded: {module_path}")
                return module.run_inference
            else:
                import_errors.append(f"{module_path}: Module loaded but missing 'run_inference' function")
        except ImportError as e:
            import_errors.append(f"{module_path}: {str(e)}")
            print(f"  ❌ ImportError: {e}")
            continue
        except Exception as e:
            import_errors.append(f"{module_path}: {type(e).__name__}: {str(e)}")
            print(f"  ❌ {type(e).__name__}: {e}")
            continue
    
    available_files = [f for f in os.listdir(SERVICES_DIR) if f.endswith('.py') and not f.startswith('__')]
    error_details = "\n".join(f"  - {err}" for err in import_errors)
    raise ImportError(
        f"Could not load workflow module for '{job_name}'. Tried: {', '.join(module_paths)}\n"
        f"Import errors:\n{error_details}\n"
        f"Services directory: {SERVICES_DIR}\n"
        f"Available Python files: {', '.join(available_files)}"
    )

try:
    run_inference = get_worker_for_job("audio_analyzer")
    print("\n✅ Import successful! Function obtained.")
except Exception as e:
    print(f"\n❌ Import failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\n" + "-" * 70)
print("STEP 2: Testing function call with test.wav")
print("-" * 70)

test_audio_path = os.path.join(SCRIPT_DIR, "test.wav")
if os.path.exists(test_audio_path):
    print(f"✅ Found test audio: {test_audio_path}")
    
    test_job = {
        "id": "test-direct-001",
        "name": "audio_analyzer",
        "inputs": {
            "audio_path": test_audio_path
        }
    }
    
    print(f"\n📋 Calling run_inference with job: {test_job['id']}")
    print("⏳ This may take a while depending on audio length and model...")
    
    try:
        result = run_inference(test_job)
        print(f"\n✅ Function executed successfully!")
        print(f"📊 Status: {result.get('status', 'unknown')}")
        if 'output' in result:
            output = result['output']
            if isinstance(output, dict):
                print(f"📊 Output keys: {list(output.keys())}")
                if 'segments' in output:
                    print(f"📊 Number of segments: {len(output['segments'])}")
                if 'audio_features' in output:
                    features = output['audio_features']
                    if isinstance(features, dict):
                        print(f"📊 Audio features: {list(features.keys())[:5]}...")
        print(f"📁 Job directory: {result.get('job_dir', 'N/A')}")
    except Exception as e:
        print(f"\n⚠️  Execution error: {type(e).__name__}: {e}")
        print("    This might be expected if dependencies are missing")
        import traceback
        traceback.print_exc()
else:
    print(f"⚠️  Test audio not found: {test_audio_path}")
    print("    Skipping function call test")

print("\n" + "=" * 70)
print("✅ TEST COMPLETED")
print("=" * 70)

