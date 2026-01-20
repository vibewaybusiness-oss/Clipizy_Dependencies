import os
import json
from typing import Dict, Optional, List

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WORKFLOW_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "flux_lora_fp8.json")

def load_workflow() -> dict:
    with open(WORKFLOW_PATH, 'r') as f:
        return json.load(f)

def modify_workflow(
    workflow: dict,
    prompt: str,
    num_refs: int,
    context: Optional[str],
    width: Optional[int],
    height: Optional[int],
    steps: int,
    cfg: Optional[float] = None,
    reference_images: Optional[Dict[str, List[str]]] = None,
    seed: Optional[int] = None,
    negative_prompt: Optional[str] = None
) -> dict:
    workflow = json.loads(json.dumps(workflow))
    
    if "6" in workflow:
        workflow["6"]["inputs"]["text"] = prompt
    
    if "17" in workflow:
        workflow["17"]["inputs"]["steps"] = steps
        if cfg is not None:
            workflow["26"]["inputs"]["guidance"] = cfg
    
    if "25" in workflow and seed is not None:
        workflow["25"]["inputs"]["noise_seed"] = seed
    
    if "46" in workflow:
        if width is not None:
            workflow["46"]["inputs"]["width"] = width
        if height is not None:
            workflow["46"]["inputs"]["height"] = height
    
    return workflow

