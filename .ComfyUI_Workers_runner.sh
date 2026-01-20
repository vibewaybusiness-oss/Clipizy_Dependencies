#!/bin/bash
cd '/root/Clipizy_Dependencies'
cd '/root/Clipizy_Dependencies/Runpod_Comfyui' && source venv/bin/activate && LAUNCH_IN_SEPARATE_TERMINALS=true bash start.sh  --queue image_generator --queue video_generator --port 8188 
