import os
import json
import uuid
import websocket
import urllib.request
import urllib.parse
import boto3
import shutil
import sys
import importlib.util
from typing import Dict, Optional, List
from urllib.parse import urlparse
from services.s3_file_upload import upload_generation_output

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMFYUI_SERVER = os.getenv("COMFYUI_SERVER", "127.0.0.1:8188")
COMFYUI_INPUT_DIR = os.path.join(SCRIPT_DIR, "ComfyUI", "input")

MODEL_TO_WORKFLOW = {
    "z_image": "workflows.image_generator.z_image.z_image",
    "flux": "workflows.image_generator.flux_generator.flux_lora_fp8",
    "flux_lora_fp8": "workflows.image_generator.flux_generator.flux_lora_fp8",
}

def download_from_s3(s3_url: str, local_path: str) -> str:
    parsed = urlparse(s3_url)
    bucket = parsed.netloc
    key = parsed.path.lstrip('/')
    
    s3_client = boto3.client('s3')
    os.makedirs(os.path.dirname(local_path), exist_ok=True)
    
    s3_client.download_file(bucket, key, local_path)
    return local_path

def download_reference_images(reference_paths_s3: Dict[str, List[str]], work_dir: str) -> Dict[str, List[str]]:
    local_paths = {}
    os.makedirs(COMFYUI_INPUT_DIR, exist_ok=True)
    
    for ref_type, paths in reference_paths_s3.items():
        local_paths[ref_type] = []
        for i, s3_path in enumerate(paths):
            if s3_path.startswith('s3://'):
                filename = os.path.basename(s3_path) or f"ref_{ref_type}_{i}.png"
                if not filename.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                    filename += '.png'
                
                local_path = os.path.join(work_dir, filename)
                download_from_s3(s3_path, local_path)
                
                comfyui_path = os.path.join(COMFYUI_INPUT_DIR, filename)
                shutil.copy2(local_path, comfyui_path)
                local_paths[ref_type].append(filename)
            elif os.path.exists(s3_path):
                filename = os.path.basename(s3_path)
                comfyui_path = os.path.join(COMFYUI_INPUT_DIR, filename)
                shutil.copy2(s3_path, comfyui_path)
                local_paths[ref_type].append(filename)
            else:
                local_paths[ref_type].append(s3_path)
    
    return local_paths

def queue_prompt(prompt: dict, prompt_id: str, client_id: str, extra_data: Optional[dict] = None):
    p = {"prompt": prompt, "client_id": client_id, "prompt_id": prompt_id}
    if extra_data:
        p["extra_data"] = extra_data
    data = json.dumps(p).encode('utf-8')
    req = urllib.request.Request(f"http://{COMFYUI_SERVER}/prompt", data=data)
    urllib.request.urlopen(req).read()

def get_image(filename: str, subfolder: str, folder_type: str):
    data = {"filename": filename, "subfolder": subfolder, "type": folder_type}
    url_values = urllib.parse.urlencode(data)
    with urllib.request.urlopen(f"http://{COMFYUI_SERVER}/view?{url_values}") as response:
        return response.read()

def get_history(prompt_id: str):
    with urllib.request.urlopen(f"http://{COMFYUI_SERVER}/history/{prompt_id}") as response:
        return json.loads(response.read())

def execute_workflow(prompt: dict, project_id: Optional[str] = None) -> dict:
    client_id = str(uuid.uuid4())
    prompt_id = str(uuid.uuid4())
    
    extra_data = {}
    if project_id:
        print(f"[IMAGE_GENERATOR] Project ID provided: {project_id}, but not setting extra_pnginfo (Impact-Pack requires full workflow structure)", flush=True)
    
    ws = websocket.WebSocket()
    ws.connect(f"ws://{COMFYUI_SERVER}/ws?clientId={client_id}")
    
    try:
        queue_prompt(prompt, prompt_id, client_id, extra_data)
        
        while True:
            out = ws.recv()
            if isinstance(out, str):
                message = json.loads(out)
                if message['type'] == 'executing':
                    data = message['data']
                    if data['node'] is None and data['prompt_id'] == prompt_id:
                        break
                elif message['type'] == 'execution_error':
                    error_data = message.get('data', {})
                    raise Exception(f"Execution error: {error_data}")
            else:
                continue
        
        history = get_history(prompt_id)
        if prompt_id not in history:
            raise Exception(f"No history found for prompt_id: {prompt_id}")
        
        history_data = history[prompt_id]
        output_images = {}
        
        for node_id in history_data.get('outputs', {}):
            node_output = history_data['outputs'][node_id]
            images_output = []
            if 'images' in node_output:
                for image in node_output['images']:
                    image_data = get_image(
                        image['filename'],
                        image.get('subfolder', ''),
                        image.get('type', 'output')
                    )
                    images_output.append({
                        'filename': image['filename'],
                        'subfolder': image.get('subfolder', ''),
                        'type': image.get('type', 'output'),
                        'data': image_data
                    })
            output_images[node_id] = images_output
        
        return {
            'prompt_id': prompt_id,
            'outputs': output_images,
            'status': 'success'
        }
    finally:
        ws.close()

def get_workflow_generator(model: Optional[str] = None):
    if not model:
        model = "z_image"
    
    workflow_module_path = MODEL_TO_WORKFLOW.get(model.lower(), MODEL_TO_WORKFLOW["z_image"])
    
    try:
        module = importlib.import_module(workflow_module_path)
        return module
    except ImportError as e:
        raise ImportError(f"Could not load workflow module '{workflow_module_path}' for model '{model}': {e}")

def run_inference(job: Dict, work_dir: Optional[str] = None, cache_dir: Optional[str] = None) -> Dict:
    inputs = job.get("inputs", {})
    
    def normalize_param(value):
        if value == "" or value is None:
            return None
        return value
    
    print(f"[IMAGE_GENERATOR] Raw job inputs: {json.dumps(inputs, indent=2)}", flush=True)
    
    prompt = inputs.get("prompt", "")
    width = inputs.get("width")
    height = inputs.get("height")
    model = inputs.get("model")
    reference_paths_s3 = inputs.get("reference_paths_s3")
    chat_id = normalize_param(inputs.get("chat_id"))
    project_id = normalize_param(inputs.get("project_id"))
    user_id = inputs.get("user_id")
    context = normalize_param(inputs.get("context"))
    seed = inputs.get("seed")
    negative_prompt = inputs.get("negative_prompt")
    steps = inputs.get("steps")
    cfg = inputs.get("cfg")
    
    orientation = normalize_param(inputs.get("orientation"))
    quality = normalize_param(inputs.get("quality"))
    guidance = inputs.get("guidance")
    
    print(f"[IMAGE_GENERATOR] Normalized params - prompt: '{prompt}', model: {model}, width: {width}, height: {height}, steps: {steps}, cfg: {cfg}, guidance: {guidance}", flush=True)
    print(f"[IMAGE_GENERATOR] Normalized params - chat_id: {chat_id}, project_id: {project_id}, user_id: {user_id}, context: {context}, orientation: {orientation}, quality: {quality}", flush=True)

    if cfg is None and guidance is not None:
        cfg = guidance
        print(f"[IMAGE_GENERATOR] Mapped guidance ({guidance}) to cfg", flush=True)

    print(f"[IMAGE_GENERATOR] Before orientation/quality derivation - width: {width}, height: {height}, steps: {steps}", flush=True)
    
    if width is None or height is None:
        if orientation == "square":
            width, height = 1024, 1024
        elif orientation == "portrait":
            width, height = 832, 1216
        elif orientation == "landscape":
            width, height = 1216, 832
        else:
            width, height = 1024, 1024

    if steps is None:
        if quality == "fast":
            steps = 4
        elif quality == "standard":
            steps = 9
        elif quality == "high":
            steps = 20
        else:
            steps = 9
        print(f"[IMAGE_GENERATOR] Derived steps ({steps}) from quality ({quality})", flush=True)

    print(f"[IMAGE_GENERATOR] After derivation - width: {width}, height: {height}, steps: {steps}, cfg: {cfg}", flush=True)

    if not work_dir:
        work_dir = os.path.join(SCRIPT_DIR, "jobs", job.get("id", str(uuid.uuid4())))
    os.makedirs(work_dir, exist_ok=True)
    
    workflow_generator = get_workflow_generator(model)
    workflow = workflow_generator.load_workflow()
    
    num_refs = 0
    reference_images = None
    
    if reference_paths_s3:
        reference_images = download_reference_images(reference_paths_s3, work_dir)
        for paths in reference_images.values():
            num_refs += len(paths)
    
    if context == "next_scene":
        steps = 4
        if cfg is None:
            cfg = 2
        print(f"[IMAGE_GENERATOR] Context 'next_scene' - set steps: {steps}, cfg: {cfg}", flush=True)
    elif context == "inpaint":
        steps = 4
        if cfg is None:
            cfg = 1
        print(f"[IMAGE_GENERATOR] Context 'inpaint' - set steps: {steps}, cfg: {cfg}", flush=True)
    elif steps is None:
        if num_refs == 0:
            steps = 9
        elif num_refs >= 1:
            steps = 4
        print(f"[IMAGE_GENERATOR] Derived steps ({steps}) from num_refs ({num_refs})", flush=True)
    
    print(f"[IMAGE_GENERATOR] Final params before workflow - prompt: '{prompt}', width: {width}, height: {height}, steps: {steps}, cfg: {cfg}, context: {context}, num_refs: {num_refs}", flush=True)
    
    modified_workflow = workflow_generator.modify_workflow(
        workflow,
        prompt,
        num_refs,
        context,
        width,
        height,
        steps,
        cfg,
        reference_images,
        seed,
        negative_prompt
    )
    
    try:
        result = execute_workflow(modified_workflow, project_id)
        
        # Get S3 bucket from environment
        s3_bucket = os.getenv('S3_BUCKET')
        
        output_images = []
        uploaded_s3_urls = []
        
        for node_id, images in result.get('outputs', {}).items():
            for image_info in images:
                # Save image data to temporary file
                filename = image_info['filename']
                temp_file_path = os.path.join(work_dir, filename)
                
                with open(temp_file_path, 'wb') as f:
                    f.write(image_info['data'])
                
                # Upload to S3 if bucket is configured and user_id is provided
                s3_url = None
                if s3_bucket and user_id:
                    try:
                        s3_url = upload_generation_output(
                            local_path=temp_file_path,
                            bucket=s3_bucket,
                            user_id=user_id,
                            generation_type='image',
                            preserve_extension=True,
                            prompt=prompt,
                            negative_prompt=negative_prompt,
                            width=width,
                            height=height,
                            steps=steps,
                            cfg=cfg,
                            seed=seed,
                            model=model,
                            context=context,
                            chat_id=chat_id,
                            project_id=project_id,
                            orientation=orientation,
                            quality=quality,
                            guidance=guidance
                        )
                        uploaded_s3_urls.append(s3_url)
                    except Exception as upload_error:
                        print(f"Warning: Failed to upload to S3: {upload_error}")
                
                output_images.append({
                    'node_id': node_id,
                    'filename': filename,
                    'subfolder': image_info.get('subfolder', ''),
                    'type': image_info.get('type', 'output'),
                    's3_url': s3_url
                })
        
        output_result = {
            'status': 'success',
            'output': {
                'images': output_images,
                's3_urls': uploaded_s3_urls,
                'prompt_id': result.get('prompt_id'),
                'chat_id': chat_id,
                'project_id': project_id,
                'user_id': user_id
            },
            'job_dir': work_dir
        }
        print(f"[IMAGE_GENERATOR] Returning success result - chat_id: {chat_id}, project_id: {project_id}, user_id: {user_id}, images_count: {len(output_images)}", flush=True)
        return output_result
    except Exception as e:
        print(f"[IMAGE_GENERATOR] Error occurred: {type(e).__name__}: {str(e)}", flush=True)
        import traceback
        print(f"[IMAGE_GENERATOR] Traceback: {traceback.format_exc()}", flush=True)
        return {
            "status": "error",
            "error": str(e),
            "output": {
                "chat_id": chat_id,
                "project_id": project_id,
                "user_id": user_id
            }
        }

