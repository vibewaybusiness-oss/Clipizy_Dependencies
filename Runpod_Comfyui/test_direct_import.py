#!/usr/bin/env python3
"""Test direct import to see the actual error"""
import sys
import os
import traceback

SCRIPT_DIR = "/root/Clipizy_Dependencies/Runpod_Comfyui"
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

print(f"sys.path[0]: {sys.path[0]}", flush=True)
print(f"Attempting import...", flush=True)

try:
    import importlib
    module = importlib.import_module("services.image_generator")
    print(f"SUCCESS! Module: {module}", flush=True)
except Exception as e:
    print(f"FAILED: {type(e).__name__}: {e}", flush=True)
    traceback.print_exc()
