from typing import Dict, List

def validate_template(template: Dict) -> List[str]:
    errors = []
    
    if 'scenes' not in template:
        errors.append("Missing 'scenes' field")
        return errors
    
    if not isinstance(template['scenes'], list):
        errors.append("'scenes' must be a list")
        return errors
    
    if len(template['scenes']) == 0:
        errors.append("'scenes' list cannot be empty")
        return errors
    
    canvas = template.get('canvas', {})
    if not canvas:
        errors.append("Missing 'canvas' field")
    else:
        if 'width' not in canvas or 'height' not in canvas or 'fps' not in canvas:
            errors.append("Canvas must have 'width', 'height', and 'fps'")
    
    for i, scene in enumerate(template['scenes']):
        if not isinstance(scene, dict):
            errors.append(f"Scene {i} must be a dictionary")
            continue
        
        if 'media_layers' not in scene:
            errors.append(f"Scene {i} missing 'media_layers'")
        
        if 'audio_tracks' not in scene:
            errors.append(f"Scene {i} missing 'audio_tracks'")
    
    return errors

def validate_scene(scene: Dict) -> List[str]:
    errors = []
    
    if 'media_layers' not in scene:
        errors.append("Missing 'media_layers'")
    
    if 'audio_tracks' not in scene:
        errors.append("Missing 'audio_tracks'")
    
    return errors

