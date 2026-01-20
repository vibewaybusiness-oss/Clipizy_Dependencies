import os
import json
from typing import Dict
from .validation import validate_template
from .video import render_scene, merge_scenes
from .s3_utils import download_with_cache, upload_file_to_s3

def run_inference(job: Dict, work_dir: str, cache_dir: str) -> Dict:
    inputs = job.get('input', {})
    template_s3 = inputs.get('template_s3')
    output_s3 = inputs.get('output_s3')
    
    if not template_s3:
        raise ValueError("Missing template_s3 in job input")
    if not output_s3:
        raise ValueError("Missing output_s3 in job input")
    
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)
    
    template_path = os.path.join(work_dir, 'template.json')
    download_with_cache(template_s3, cache_dir)
    
    if template_s3.startswith('s3://'):
        from urllib.parse import urlparse
        import boto3
        parsed = urlparse(template_s3)
        bucket = parsed.netloc
        key = parsed.path.lstrip('/')
        s3_client = boto3.client('s3')
        s3_client.download_file(bucket, key, template_path)
    else:
        template_path = template_s3
    
    with open(template_path, 'r') as f:
        template = json.load(f)
    
    errors = validate_template(template)
    if errors:
        raise ValueError(f"Template validation failed: {', '.join(errors)}")
    
    canvas = template.get('canvas', {})
    scenes = template.get('scenes', [])
    
    scene_paths = []
    transitions = []
    
    for i, scene in enumerate(scenes):
        scene_path = render_scene(scene, canvas, i, work_dir, cache_dir)
        scene_paths.append(scene_path)
        
        if i < len(scenes) - 1:
            transitions.append(scene.get('transition_out', {}))
    
    output_path = os.path.join(work_dir, 'output.mp4')
    merge_scenes(scene_paths, transitions, output_path)
    
    if output_s3.startswith('s3://'):
        upload_file_to_s3(output_path, output_s3)
        final_output = output_s3
    else:
        import shutil
        os.makedirs(os.path.dirname(output_s3) if os.path.dirname(output_s3) else '.', exist_ok=True)
        shutil.copy(output_path, output_s3)
        final_output = output_s3
    
    return {
        'status': 'success',
        'output_url': final_output
    }

