#!/usr/bin/env python3
import sys
import os

print("Quick Test: Verifying workflow imports...")
print("=" * 60)

try:
    from workflows.image_generator.z_image import z_image
    print("✅ z_image imported")
    wf = z_image.load_workflow()
    print(f"✅ z_image workflow loaded ({len(wf)} nodes)")
except Exception as e:
    print(f"❌ z_image failed: {e}")
    sys.exit(1)

try:
    from workflows.image_generator.flux_generator import flux_lora_fp8
    print("✅ flux_lora_fp8 imported")
    wf = flux_lora_fp8.load_workflow()
    print(f"✅ flux_lora_fp8 workflow loaded ({len(wf)} nodes)")
except Exception as e:
    print(f"❌ flux_lora_fp8 failed: {e}")
    sys.exit(1)

try:
    from workflows.video_generator.wan_turbo_5b import video_generator
    print("✅ video_generator imported")
    wf = video_generator.load_workflow()
    print(f"✅ video_generator workflow loaded ({len(wf)} nodes)")
except Exception as e:
    print(f"❌ video_generator failed: {e}")
    sys.exit(1)

try:
    from services.pod_worker_image_generator import get_workflow_generator
    mod = get_workflow_generator("z_image")
    print("✅ Model routing works")
except Exception as e:
    print(f"❌ Model routing failed: {e}")
    sys.exit(1)

print("=" * 60)
print("✅ All basic tests passed!")
print("\nTo run full test suite:")
print("  python3 test_pod_worker.py")

