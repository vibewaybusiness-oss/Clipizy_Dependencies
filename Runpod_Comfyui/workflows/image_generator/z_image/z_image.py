import os
import json
from typing import Dict, Optional, List

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WORKFLOW_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "z_image.json")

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
    
    if context == "next_scene":
        select_workflow = 5
        if cfg is None:
            cfg = 2
    elif context == "inpaint":
        select_workflow = 4
        if cfg is None:
            cfg = 1
    else:
        select_workflow = 1
        if num_refs == 1:
            select_workflow = 2
        elif num_refs == 2:
            select_workflow = 3
        elif num_refs == 3:
            select_workflow = 4
    
    if "163" in workflow:
        workflow["163"]["inputs"]["value"] = select_workflow
    
    if "3" in workflow:
        workflow["3"]["inputs"]["steps"] = steps
        if cfg is not None:
            workflow["3"]["inputs"]["cfg"] = cfg
        if seed is not None:
            workflow["3"]["inputs"]["seed"] = seed
    
    if "158" in workflow:
        workflow["158"]["inputs"]["value"] = prompt
    
    if "159" in workflow and negative_prompt is not None:
        workflow["159"]["inputs"]["value"] = negative_prompt
    
    if width is not None and height is not None:
        if "189:185" in workflow:
            workflow["189:185"]["inputs"]["width"] = width
            workflow["189:185"]["inputs"]["height"] = height
    
    if reference_images:
        ref_list = []
        for ref_type, paths in reference_images.items():
            ref_list.extend(paths)
        
        if len(ref_list) >= 1 and "223" in workflow:
            workflow["223"]["inputs"]["image"] = ref_list[0]
        if len(ref_list) >= 2 and "208" in workflow:
            workflow["208"]["inputs"]["image"] = ref_list[1]
        if len(ref_list) >= 3 and "224" in workflow:
            workflow["224"]["inputs"]["image"] = ref_list[2]
    
    if context == "inpaint":
        if "363" in workflow:
            workflow["363"]["inputs"]["strength_model"] = 1.0
    
    return workflow

