#!/usr/bin/env python3
"""
Script to fix GLIBC compatibility issue with sageattention
This rebuilds sageattention from source to match the system's GLIBC version
"""
import subprocess
import sys
import os

def run_command(cmd, check=True):
    """Run a shell command and return the result"""
    print(f"Running: {cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and result.returncode != 0:
        print(f"ERROR: Command failed with exit code {result.returncode}")
        print(f"STDOUT: {result.stdout}")
        print(f"STDERR: {result.stderr}")
        sys.exit(1)
    return result

def main():
    # Paths
    venv_path = "/root/Clipizy_Dependencies/Runpod_Comfyui/venv"
    python = os.path.join(venv_path, "bin", "python")
    pip = os.path.join(venv_path, "bin", "pip")
    
    if not os.path.exists(python):
        print(f"ERROR: Python not found at {python}")
        sys.exit(1)
    
    print("Checking current GLIBC version...")
    try:
        result = run_command("ldd --version", check=False)
        if result.returncode == 0:
            print(result.stdout.split('\n')[0])
        else:
            print("Could not check GLIBC version")
    except Exception as e:
        print(f"Could not check GLIBC version: {e}")
    
    print("\nUninstalling existing sageattention...")
    run_command(f"{pip} uninstall -y sageattention", check=False)
    
    print("\nInstalling build dependencies...")
    run_command(f"{pip} install --upgrade pip setuptools wheel ninja")
    
    print("\nInstalling sageattention from source (this may take a while)...")
    run_command(f"{pip} install --no-binary sageattention sageattention")
    
    print("\nVerifying installation...")
    result = run_command(
        f'{python} -c "from sageattention import sageattn; print(\'sageattention imported successfully!\')"',
        check=False
    )
    
    if result.returncode != 0:
        print("ERROR: Failed to import sageattention after rebuild")
        print(f"STDOUT: {result.stdout}")
        print(f"STDERR: {result.stderr}")
        sys.exit(1)
    
    print("\n✓ sageattention has been successfully rebuilt and installed!")

if __name__ == "__main__":
    main()

