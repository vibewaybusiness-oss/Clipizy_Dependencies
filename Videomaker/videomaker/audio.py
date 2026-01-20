import subprocess
import os
from typing import Dict, List, Optional

def build_audio_filter(audio_tracks: Dict, scene_duration: float) -> str:
    processed_clips = []
    input_idx = 0
    
    for track_type, clips in audio_tracks.items():
        if not clips:
            continue
        
        for clip in clips:
            src = clip.get('src', '')
            if not src or not os.path.exists(src):
                continue
            
            processed_clips.append({
                'input_idx': input_idx,
                'start': clip.get('start', 0),
                'end': clip.get('end', scene_duration),
                'volume': clip.get('volume', 1.0),
                'track_type': track_type
            })
            input_idx += 1
    
    if len(processed_clips) == 0:
        return None
    
    filter_parts = []
    music_streams = []
    voiceover_streams = []
    other_streams = []
    
    for clip in processed_clips:
        idx = clip['input_idx']
        start = clip['start']
        end = clip['end']
        volume = clip['volume']
        duration = end - start
        
        filter_str = f"[{idx}:a]atrim=start=0:duration={duration},asetpts=PTS-STARTPTS,volume={volume},adelay={int(start * 1000)}|{int(start * 1000)}[a{idx}]"
        filter_parts.append(filter_str)
        
        if clip['track_type'] == 'music':
            music_streams.append(f"[a{idx}]")
        elif clip['track_type'] == 'voiceover':
            voiceover_streams.append(f"[a{idx}]")
        else:
            other_streams.append(f"[a{idx}]")
    
    all_streams = music_streams + voiceover_streams + other_streams
    
    if len(all_streams) == 1:
        return ';'.join(filter_parts) + f";{all_streams[0]}[outa]"
    
    if len(music_streams) > 1:
        music_mix = f"{''.join(music_streams)}amix=inputs={len(music_streams)}:duration=longest[m]"
        filter_parts.append(music_mix)
        music_output = "[m]"
    elif len(music_streams) == 1:
        music_output = music_streams[0]
    else:
        music_output = None
    
    if len(voiceover_streams) > 1:
        vo_mix = f"{''.join(voiceover_streams)}amix=inputs={len(voiceover_streams)}:duration=longest[v]"
        filter_parts.append(vo_mix)
        vo_output = "[v]"
    elif len(voiceover_streams) == 1:
        vo_output = voiceover_streams[0]
    else:
        vo_output = None
    
    final_streams = []
    if music_output:
        final_streams.append(music_output)
    if vo_output:
        final_streams.append(vo_output)
    if len(other_streams) > 0:
        final_streams.extend(other_streams)
    
    if len(final_streams) == 0:
        return None
    elif len(final_streams) == 1:
        return ';'.join(filter_parts) + f";{final_streams[0]}[outa]"
    else:
        final_mix = f"{''.join(final_streams)}amix=inputs={len(final_streams)}:duration=longest[outa]"
        filter_parts.append(final_mix)
        return ';'.join(filter_parts)

def process_audio_for_scene(audio_tracks: Dict, scene_duration: float, output_path: str, cache_dir: str):
    from .s3_utils import download_with_cache
    
    processed_tracks = {}
    
    for track_type, clips in audio_tracks.items():
        if not clips:
            continue
        
        processed_clips = []
        for clip in clips:
            src = clip.get('src', '')
            if src.startswith('s3://'):
                src = download_with_cache(src, cache_dir)
            
            if os.path.exists(src):
                processed_clips.append({
                    'src': src,
                    'start': clip.get('start', 0),
                    'end': clip.get('end', scene_duration),
                    'volume': clip.get('volume', 1.0)
                })
        
        if processed_clips:
            processed_tracks[track_type] = processed_clips
    
    if not processed_tracks:
        return None
    
    audio_filter = build_audio_filter(processed_tracks, scene_duration)
    
    if not audio_filter:
        return None
    
    input_files = []
    for track_type, clips in processed_tracks.items():
        for clip in clips:
            input_files.append(clip['src'])
    
    cmd = [
        'ffmpeg',
        '-y',
        *sum([['-i', src] for src in input_files], []),
        '-filter_complex', audio_filter,
        '-map', '[outa]',
        '-c:a', 'aac',
        '-b:a', '192k',
        output_path
    ]
    
    result = subprocess.run(cmd, check=True, capture_output=True)
    return output_path

