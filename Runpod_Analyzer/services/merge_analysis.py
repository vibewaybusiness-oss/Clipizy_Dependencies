import json
from typing import List, Dict, Tuple
from .frequencies import analyze_segment_comprehensive, load_audio
from .style_inference import infer_genre, extract_mood, extract_themes, detect_narrative_pov
from .analyzer_service import extract_lyrics_with_timestamps, filter_noise_segments

def align_segments_to_lyrics(segments: List[Tuple[float, float]], lyrics: List[Dict]) -> List[Tuple[float, float]]:
    if not lyrics:
        return segments
    
    aligned = []
    lyric_starts = [lyric['start_sec'] for lyric in lyrics]
    
    for seg_start, seg_end in segments:
        aligned_start = seg_start
        aligned_end = seg_end
        
        for lyric_start in lyric_starts:
            if abs(lyric_start - seg_start) < 2.0:
                aligned_start = lyric_start
            if abs(lyric_start - seg_end) < 2.0:
                aligned_end = lyric_start
        
        aligned.append((aligned_start, aligned_end))
    
    return aligned

def calculate_segment_similarity(seg1_features: Dict, seg2_features: Dict, seg1_lyrics: str, seg2_lyrics: str, seg1_duration: float, seg2_duration: float) -> float:
    similarity = 0.0
    
    rms_sim = 1.0 - abs(seg1_features.get('rms_mean', 0) - seg2_features.get('rms_mean', 0)) / (max(seg1_features.get('rms_mean', 1), seg2_features.get('rms_mean', 1)) + 1e-10)
    spectral_sim = 1.0 - abs(seg1_features.get('spectral_centroid_mean', 0) - seg2_features.get('spectral_centroid_mean', 0)) / (max(seg1_features.get('spectral_centroid_mean', 1), seg2_features.get('spectral_centroid_mean', 1)) + 1e-10)
    
    audio_sim = (rms_sim + spectral_sim) / 2.0
    similarity += audio_sim * 0.3
    
    wpm1 = len(seg1_lyrics.split()) / (seg1_duration / 60.0) if seg1_duration > 0 else 0
    wpm2 = len(seg2_lyrics.split()) / (seg2_duration / 60.0) if seg2_duration > 0 else 0
    wpm_sim = 1.0 - abs(wpm1 - wpm2) / (max(wpm1, wpm2, 1) + 1e-10)
    similarity += wpm_sim * 0.2
    
    lyric_gap = abs(len(seg1_lyrics) - len(seg2_lyrics)) / (max(len(seg1_lyrics), len(seg2_lyrics), 1) + 1e-10)
    lyric_sim = 1.0 - lyric_gap
    similarity += lyric_sim * 0.15
    
    duration_sim = 1.0 - abs(seg1_duration - seg2_duration) / (max(seg1_duration, seg2_duration, 1) + 1e-10)
    similarity += duration_sim * 0.15
    
    energy_sim = 1.0 - abs(seg1_features.get('rms_mean', 0) - seg2_features.get('rms_mean', 0)) / (max(seg1_features.get('rms_mean', 1), seg2_features.get('rms_mean', 1)) + 1e-10)
    similarity += energy_sim * 0.1
    
    rel_duration_sim = min(seg1_duration, seg2_duration) / (max(seg1_duration, seg2_duration, 1) + 1e-10)
    similarity += rel_duration_sim * 0.1
    
    return similarity

def merge_similar_segments(segments: List[Dict], y, sr) -> List[Dict]:
    if len(segments) <= 1:
        return segments
    
    merged = []
    i = 0
    
    while i < len(segments):
        current = segments[i]
        merged.append(current)
        
        j = i + 1
        while j < len(segments):
            next_seg = segments[j]
            
            similarity = calculate_segment_similarity(
                current.get('music_features', {}),
                next_seg.get('music_features', {}),
                current.get('lyrics', ''),
                next_seg.get('lyrics', ''),
                current.get('end_sec', 0) - current.get('start_sec', 0),
                next_seg.get('end_sec', 0) - next_seg.get('start_sec', 0)
            )
            
            if similarity >= 0.65:
                current['end_sec'] = next_seg.get('end_sec', current.get('end_sec', 0))
                current['lyrics'] = (current.get('lyrics', '') + ' ' + next_seg.get('lyrics', '')).strip()
                # Preserve sensitivity score (use minimum/strongest sensitivity when merging)
                if 'sensitivity' in next_seg:
                    current_sens = current.get('sensitivity', 2)
                    next_sens = next_seg.get('sensitivity', 2)
                    current['sensitivity'] = min(current_sens, next_sens)  # Use lower (stronger) sensitivity
                j += 1
            else:
                break
        
        i = j
    
    return merged

def create_final_output(segments: List[Dict], lyrics: List[Dict], audio_features: Dict, y, sr) -> Dict:
    import uuid
    from datetime import datetime
    
    total_duration = len(y) / sr if y is not None and sr > 0 else 0
    
    full_lyrics_text = ' '.join([lyric.get('text', '') for lyric in lyrics])
    tempo_bpm = audio_features.get('tempo_bpm', 120.0)
    words_per_sec = len(full_lyrics_text.split()) / total_duration if total_duration > 0 else 0
    
    genre = infer_genre(full_lyrics_text, tempo_bpm, words_per_sec)
    moods = extract_mood(full_lyrics_text)
    themes = extract_themes(full_lyrics_text)
    pov = detect_narrative_pov(full_lyrics_text)
    
    time_signature = "4/4"
    if 'beats' in audio_features and len(audio_features['beats']) > 0:
        from .frequencies import estimate_time_signature
        import numpy as np
        beats = np.array(audio_features['beats'])
        time_signature = estimate_time_signature(beats, tempo_bpm)
    
    genre_display = genre.replace('_', ' ').title()
    genre_lower = genre.replace('_', ' ')
    
    segments_timing = {}
    for i, seg in enumerate(segments):
        start_sec = seg.get('start_sec', 0)
        end_sec = seg.get('end_sec', 0)
        duration = end_sec - start_sec
        rms_mean = seg.get('music_features', {}).get('rms_mean', 0)
        
        if rms_mean < 0.1:
            energy_level = "low"
        elif rms_mean >= 0.15:
            energy_level = "high"
        else:
            energy_level = "medium"
        
        segments_timing[str(i + 1)] = {
            'start_sec': round(start_sec, 2),
            'end_sec': round(end_sec, 2),
            'duration': round(duration, 2),
            'energy': {
                'rms_mean': round(rms_mean, 3),
                'level': energy_level
            },
            'section_type': seg.get('section_type', 'verse')
        }
    
    formatted_segments = []
    for seg in segments:
        music_features = seg.get('music_features', {})
        rms_mean = music_features.get('rms_mean', 0)
        
        if rms_mean < 0.1:
            energy_level = "low"
        elif rms_mean >= 0.15:
            energy_level = "high"
        else:
            energy_level = "medium"
        
        formatted_seg = {
            'segment_number': seg.get('segment_number', 0),
            'start_sec': round(seg.get('start_sec', 0), 2),
            'end_sec': round(seg.get('end_sec', 0), 2),
            'lyrics': seg.get('lyrics', ''),
            'section_type': seg.get('section_type', 'verse'),
            'sensitivity': seg.get('sensitivity', 2),  # Sensitivity score (1-3)
            'music_features': {
                'tempo_bpm': round(music_features.get('tempo_bpm', 0), 1),
                'energy_level': energy_level,
                'spectral_brightness': music_features.get('spectral_brightness', 'neutral'),
                'key': music_features.get('key', 'C'),
                'beat_count': music_features.get('beat_count', 0),
                'character': music_features.get('character', 'harmonic_dominant')
            },
            'rms_mean': rms_mean
        }
        formatted_segments.append(formatted_seg)
    
    return {
        'track_summary': {
            'duration_seconds': round(float(total_duration), 2),
            'tempo_bpm': round(float(tempo_bpm), 1),
            'time_signature': time_signature,
            'segments_count': len(segments),
            'lyrics_segments_count': len(lyrics),
            'short_text_summary': genre_display,
            'segments_timing': segments_timing
        },
        'lyrics': lyrics,
        'semantic_analysis': {
            'primary_genre': genre_lower,
            'mood': moods,
            'themes': themes,
            'narrative_pov': pov
        },
        'segment_analyses': formatted_segments,
        'metadata': {
            'analysis_id': str(uuid.uuid4()),
            'timestamp': datetime.now().isoformat(),
            'audio_duration': float(total_duration),
            'total_segments': len(segments)
        }
    }

