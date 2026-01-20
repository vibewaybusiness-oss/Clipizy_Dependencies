import subprocess
import os
import json
import tempfile
from typing import Dict, List

def render_scene(scene: Dict, canvas: Dict, scene_idx: int, work_dir: str, cache_dir: str) -> str:
    scene_duration = scene.get('duration', 10.0)
    width = scene.get('canvas', {}).get('width', canvas.get('width', 1080))
    height = scene.get('canvas', {}).get('height', canvas.get('height', 1920))
    fps = scene.get('canvas', {}).get('fps', canvas.get('fps', 30))
    background = scene.get('canvas', {}).get('background', canvas.get('background', 'black'))
    
    output_path = os.path.join(work_dir, f'scene_{scene_idx}.mp4')
    
    from .s3_utils import download_with_cache
    from .audio import process_audio_for_scene
    
    base_filter = f"color=c={background}:s={width}x{height}:r={fps}:d={scene_duration}[base]"
    
    overlay_filters = []
    current_layer = "[base]"
    
    media_layers = scene.get('media_layers', [])
    video_inputs = []
    video_input_count = 0
    
    for i, layer in enumerate(media_layers):
        layer_type = layer.get('type', 'image')
        start = layer.get('start', 0)
        end = layer.get('end', scene_duration)
        enable_expr = f"between(t,{start},{end})"
        
        if layer_type == 'image' or layer_type == 'video' or layer_type == 'greenscreen_video':
            src = layer.get('src') or layer.get('s3_url', '')
            if src.startswith('s3://'):
                src = download_with_cache(src, cache_dir)
            
            if not os.path.exists(src):
                continue
            
            video_inputs.append(src)
            video_input_count += 1
            input_idx = video_input_count
            
            fit = layer.get('fit', 'contain')
            opacity = layer.get('opacity', 1.0)
            rotate = layer.get('rotate_deg', 0)
            fade_in = layer.get('fade_in', 0)
            fade_out = layer.get('fade_out', 0)
            
            scale_filter = f"[{input_idx}:v]scale={width}:{height}:force_original_aspect_ratio=decrease"
            
            if fit == 'cover':
                scale_filter = f"[{input_idx}:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
            elif fit == 'stretch':
                scale_filter = f"[{input_idx}:v]scale={width}:{height}"
            
            if layer_type == 'greenscreen_video':
                chroma_key = layer.get('chroma_key', {})
                chroma_color = chroma_key.get('color', '0x00FF00')
                similarity = chroma_key.get('similarity', 0.12)
                blend = chroma_key.get('blend', 0.0)
                scale_filter += f",chromakey=color={chroma_color}:similarity={similarity}:blend={blend}"
            
            if rotate != 0:
                scale_filter += f",rotate={rotate}*PI/180"
            
            if opacity < 1.0:
                scale_filter += f",format=yuva420p,colorchannelmixer=aa={opacity}"
            
            if fade_in > 0 or fade_out > 0:
                fade_filter = f"fade=t=in:st={start}:d={fade_in}:alpha=1"
                if fade_out > 0:
                    fade_filter += f",fade=t=out:st={end-fade_out}:d={fade_out}:alpha=1"
                scale_filter += f",{fade_filter}"
            
            overlay_filter = f"{scale_filter}[v{i}];{current_layer}[v{i}]overlay=enable='{enable_expr}'[out{i}]"
            overlay_filters.append(overlay_filter)
            current_layer = f"[out{i}]"
        
        elif layer_type == 'text':
            text = layer.get('text', '')
            x = layer.get('x', 10)
            y = layer.get('y', 10)
            fontsize = layer.get('fontsize', 24)
            color = layer.get('color', layer.get('fontcolor', 'white'))
            
            drawtext_filter = f"drawtext=text='{text}':x={x}:y={y}:fontsize={fontsize}:fontcolor={color}:enable='{enable_expr}'"
            overlay_filter = f"{current_layer}{drawtext_filter}[out{i}]"
            overlay_filters.append(overlay_filter)
            current_layer = f"[out{i}]"
        
        elif layer_type == 'white_screen' or layer_type == 'black_screen' or layer_type == 'color':
            color_val = 'white' if layer_type == 'white_screen' else ('black' if layer_type == 'black_screen' else layer.get('color', 'red'))
            fade_in = layer.get('fade_in', 0)
            fade_out = layer.get('fade_out', 0)
            
            color_duration = end - start
            color_filter = f"color=c={color_val}:s={width}x{height}:r={fps}:d={color_duration}[color{i}]"
            
            if fade_in > 0 or fade_out > 0:
                fade_filter = f"fade=t=in:st=0:d={fade_in}:alpha=1"
                if fade_out > 0:
                    fade_filter += f",fade=t=out:st={color_duration-fade_out}:d={fade_out}:alpha=1"
                color_filter = f"{color_filter};[color{i}]{fade_filter}[fade{i}]"
                color_output = f"[fade{i}]"
            else:
                color_output = f"[color{i}]"
            
            overlay_filter = f"{current_layer}{color_output}overlay=enable='{enable_expr}'[out{i}]"
            overlay_filters.append(color_filter + ';' + overlay_filter)
            current_layer = f"[out{i}]"
    
    audio_tracks = scene.get('audio_tracks', {})
    audio_path = None
    if audio_tracks:
        from .audio import process_audio_for_scene
        audio_path = os.path.join(work_dir, f'scene_{scene_idx}_audio.aac')
        process_audio_for_scene(audio_tracks, scene_duration, audio_path, cache_dir)
    
    subtitles = scene.get('subtitles', [])
    subtitle_path = None
    if subtitles:
        subtitle_path = os.path.join(work_dir, f'scene_{scene_idx}.srt')
        with open(subtitle_path, 'w') as f:
            for idx, sub in enumerate(subtitles):
                start_time = sub.get('start', 0)
                end_time = sub.get('end', start_time + 1)
                text = sub.get('text', '')
                
                start_h = int(start_time // 3600)
                start_m = int((start_time % 3600) // 60)
                start_s = int(start_time % 60)
                start_ms = int((start_time % 1) * 1000)
                
                end_h = int(end_time // 3600)
                end_m = int((end_time % 3600) // 60)
                end_s = int(end_time % 60)
                end_ms = int((end_time % 1) * 1000)
                
                f.write(f"{idx + 1}\n")
                f.write(f"{start_h:02d}:{start_m:02d}:{start_s:02d},{start_ms:03d} --> {end_h:02d}:{end_m:02d}:{end_s:02d},{end_ms:03d}\n")
                f.write(f"{text}\n\n")
    
    complex_filter = base_filter
    if overlay_filters:
        complex_filter += ';' + ';'.join(overlay_filters)
    
    final_output = f"[out{len(overlay_filters)-1}]" if overlay_filters else "[base]"
    
    if subtitle_path and os.path.exists(subtitle_path):
        complex_filter += f";{final_output}subtitles='{os.path.abspath(subtitle_path)}'[final]"
        final_output = "[final]"
    
    encoder = 'libx264'
    encoder_preset = 'medium'
    
    cmd = [
        'ffmpeg',
        '-y',
        '-f', 'lavfi',
        '-i', f"color=c={background}:s={width}x{height}:r={fps}:d={scene_duration}",
        *sum([['-i', src] for src in video_inputs], []),
    ]
    
    if audio_path and os.path.exists(audio_path):
        cmd.extend(['-i', audio_path])
    
    cmd.extend([
        '-filter_complex', complex_filter,
        '-map', final_output,
        '-c:v', encoder,
        '-preset', encoder_preset,
        '-pix_fmt', 'yuv420p',
        '-t', str(scene_duration)
    ])
    
    if audio_path and os.path.exists(audio_path):
        audio_input_idx = 1 + len(video_inputs)
        cmd.extend(['-c:a', 'aac', '-map', f'{audio_input_idx}:a'])
    
    cmd.append(output_path)
    
    subprocess.run(cmd, check=True, capture_output=True)
    return output_path

def merge_scenes(scene_paths: List[str], transitions: List[Dict], output_path: str):
    if len(scene_paths) == 1:
        import shutil
        shutil.copy(scene_paths[0], output_path)
        return
    
    concat_file = tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False)
    try:
        for path in scene_paths:
            concat_file.write(f"file '{os.path.abspath(path)}'\n")
        concat_file.close()
        
        cmd = [
            'ffmpeg',
            '-y',
            '-f', 'concat',
            '-safe', '0',
            '-i', concat_file.name,
            '-c', 'copy',
            output_path
        ]
        
        subprocess.run(cmd, check=True, capture_output=True)
    finally:
        if os.path.exists(concat_file.name):
            os.unlink(concat_file.name)

