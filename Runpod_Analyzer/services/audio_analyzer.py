import os
import tempfile
from typing import Dict, Optional
import librosa
import numpy as np
from .frequencies import load_audio, extract_audio_features, detect_music_segments_precise, analyze_segment_comprehensive, create_visualization, _beat_times, _downbeats_from_beats, classify_section_type, analyze_repetition_patterns
from .analyzer_service import transcribe_audio, extract_lyrics_with_timestamps, filter_noise_segments
from .merge_analysis import align_segments_to_lyrics, merge_similar_segments, create_final_output
from .s3_file_upload import download_file

def run_inference(job: Dict, work_dir: Optional[str] = None, cache_dir: Optional[str] = None) -> Dict:
    inputs = job.get('inputs', {})
    
    audio_url = inputs.get('audio_url') or inputs.get('s3_url') or inputs.get('audio_path')
    if not audio_url:
        raise ValueError("No audio URL or path provided in job inputs")
    
    if work_dir is None:
        work_dir = os.path.join('/tmp/jobs', job.get('id', 'temp'))
    if cache_dir is None:
        cache_dir = os.path.join(work_dir, 's3cache')
    
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)
    
    local_audio_path = os.path.join(work_dir, 'audio_input.wav')
    
    if os.path.exists(audio_url):
        local_audio_path = audio_url
    else:
        download_file(audio_url, local_audio_path)
    
    y, sr = load_audio(local_audio_path)
    duration = len(y) / sr
    
    audio_features = extract_audio_features(y, sr)
    tempo_bpm = audio_features.get('tempo_bpm', 120.0)
    
    # Use the new precise detection which returns internal details
    # Primary detection based on RMS energy shifts, multi-feature disabled
    # Always runs multi-level sensitivity analysis (levels 1-3, thresholds 4, 7, 10)
    # Each peak gets a sensitivity score (1-3) based on the lowest sensitivity where it appears
    # Use small gap in detection (0.5s) to capture all candidates; filtering happens below
    det_results = detect_music_segments_precise(y, sr, tempo_hint=tempo_bpm, min_gap_seconds=0.5, use_multi_feature=False)
    if len(det_results) == 9:
        final_peak_times, final_peak_scores, times, rms_db, ma_short, ma_long, score_z, segments_debug, final_peak_confidences = det_results
    else:
        final_peak_times, final_peak_scores, times, rms_db, ma_short, ma_long, score_z, segments_debug = det_results
        final_peak_confidences = np.ones(len(final_peak_times))
    
    def map_confidence_to_sensitivity(confidence):
        if confidence >= 0.95:
            return 1
        elif confidence >= 0.75:
            return 2
        else:
            return 3
    
    peak_sensitivity_map = {}
    for peak_time, confidence in zip(final_peak_times, final_peak_confidences):
        peak_sensitivity_map[peak_time] = map_confidence_to_sensitivity(confidence)
    
    exclude_start_seconds = 10.0
    exclude_end_seconds = 10.0
    
    filtered_segment_points = [p for p in final_peak_times 
                               if p >= exclude_start_seconds and p <= (duration - exclude_end_seconds)]
    
    # Apply 5-second minimum gap filter to segment points
    min_segment_gap = 5.0
    
    def get_importance(t):
        idx = np.argmin(np.abs(times - t))
        
        # Use a TIGHT window (+/- 0.25s) to measure LOCAL SHARPNESS/FLUX.
        # Broad windows smear the score; tight windows favor sharp transients (onsets).
        frame_dist = times[1] - times[0] if len(times) > 1 else 0.023
        window_duration = 0.25 
        window_frames = max(1, int(window_duration / frame_dist))
        
        start_idx = max(0, idx - window_frames)
        end_idx = min(len(rms_db), idx + window_frames)
        
        if end_idx <= start_idx:
            return 0.0
            
        local_rms = rms_db[start_idx:end_idx]
        # High range in short time = Sharp Transition (Good fit)
        val_range = np.max(local_rms) - np.min(local_rms)
        
        # Trend detection in the same tight window
        # Split local window into pre and post
        mid_local = idx - start_idx
        pre_rms = local_rms[:mid_local]
        post_rms = local_rms[mid_local:]
        
        if len(pre_rms) > 0 and len(post_rms) > 0:
            pre_energy = np.mean(pre_rms)
            post_energy = np.mean(post_rms)
            
            # Prioritize Ascending (Entrance) over Descending (Exit)
            if post_energy > pre_energy + 1.0: # +1dB in 0.25s is significant
                val_range *= 1.5 # 50% bonus for sharp rises
        
        return val_range

    if len(filtered_segment_points) > 0:
        # Sort by time
        filtered_segment_points = sorted(filtered_segment_points)
        
        # Calculate importance for all points
        point_importance = {p: get_importance(p) for p in filtered_segment_points}
        
        filtered_with_gap = [filtered_segment_points[0]]
        
        for point in filtered_segment_points[1:]:
            last_point = filtered_with_gap[-1]
            if point - last_point < min_segment_gap:
                print("\n" + "="*80)
                print(f"SEGMENTS WITHIN {min_segment_gap}s DETECTED")
                print("="*80)
                print(f"Time Gap: {point - last_point:.2f} seconds")
                print(f"\nSegment 1 @ {last_point:.2f}s:")
                print(f"  - Importance Score: {point_importance[last_point]:.4f}")
                print(f"  - Sensitivity: {peak_sensitivity_map.get(last_point, 'N/A')}")
                
                idx1 = np.argmin(np.abs(times - last_point))
                frame_dist = times[1] - times[0] if len(times) > 1 else 0.023
                window_frames = max(1, int(0.25 / frame_dist))
                start_idx1 = max(0, idx1 - window_frames)
                end_idx1 = min(len(rms_db), idx1 + window_frames)
                local_rms1 = rms_db[start_idx1:end_idx1]
                mid_local1 = idx1 - start_idx1
                pre_rms1 = local_rms1[:mid_local1]
                post_rms1 = local_rms1[mid_local1:]
                
                if len(local_rms1) > 0:
                    print(f"  - RMS Range (0.25s window): {np.max(local_rms1) - np.min(local_rms1):.4f} dB")
                if len(pre_rms1) > 0 and len(post_rms1) > 0:
                    pre_energy1 = np.mean(pre_rms1)
                    post_energy1 = np.mean(post_rms1)
                    energy_change1 = post_energy1 - pre_energy1
                    print(f"  - Pre-segment Energy: {pre_energy1:.4f} dB")
                    print(f"  - Post-segment Energy: {post_energy1:.4f} dB")
                    print(f"  - Energy Change: {energy_change1:+.4f} dB")
                    if energy_change1 > 1.0:
                        print(f"  - Type: ASCENDING (sharp rise, 50% bonus)")
                
                print(f"\nSegment 2 @ {point:.2f}s:")
                print(f"  - Importance Score: {point_importance[point]:.4f}")
                print(f"  - Sensitivity: {peak_sensitivity_map.get(point, 'N/A')}")
                
                idx2 = np.argmin(np.abs(times - point))
                start_idx2 = max(0, idx2 - window_frames)
                end_idx2 = min(len(rms_db), idx2 + window_frames)
                local_rms2 = rms_db[start_idx2:end_idx2]
                mid_local2 = idx2 - start_idx2
                pre_rms2 = local_rms2[:mid_local2]
                post_rms2 = local_rms2[mid_local2:]
                
                if len(local_rms2) > 0:
                    print(f"  - RMS Range (0.25s window): {np.max(local_rms2) - np.min(local_rms2):.4f} dB")
                if len(pre_rms2) > 0 and len(post_rms2) > 0:
                    pre_energy2 = np.mean(pre_rms2)
                    post_energy2 = np.mean(post_rms2)
                    energy_change2 = post_energy2 - pre_energy2
                    print(f"  - Pre-segment Energy: {pre_energy2:.4f} dB")
                    print(f"  - Post-segment Energy: {post_energy2:.4f} dB")
                    print(f"  - Energy Change: {energy_change2:+.4f} dB")
                    if energy_change2 > 1.0:
                        print(f"  - Type: ASCENDING (sharp rise, 50% bonus)")
                
                if point_importance[point] > point_importance[last_point]:
                    print(f"\nDECISION: Replacing Segment 1 with Segment 2 (higher importance)")
                    filtered_with_gap[-1] = point
                else:
                    print(f"\nDECISION: Keeping Segment 1 (higher or equal importance)")
                print("="*80 + "\n")
            else:
                filtered_with_gap.append(point)
        
        # Add boundaries only if they don't violate the gap
        segment_points = [exclude_start_seconds]
        
        # Helper to safely add points checking gap with previous
        current_last = segment_points[-1]
        for point in filtered_with_gap:
            if point - current_last >= min_segment_gap:
                segment_points.append(point)
                current_last = point
            elif point_importance.get(point, 0) > get_importance(current_last) and current_last != exclude_start_seconds:
                print("\n" + "="*80)
                print(f"BOUNDARY CONFLICT: Segment within {min_segment_gap}s of previous")
                print("="*80)
                print(f"Time Gap: {point - current_last:.2f} seconds")
                print(f"\nCurrent Last @ {current_last:.2f}s:")
                print(f"  - Importance Score: {get_importance(current_last):.4f}")
                
                idx_curr = np.argmin(np.abs(times - current_last))
                frame_dist = times[1] - times[0] if len(times) > 1 else 0.023
                window_frames = max(1, int(0.25 / frame_dist))
                start_idx_curr = max(0, idx_curr - window_frames)
                end_idx_curr = min(len(rms_db), idx_curr + window_frames)
                local_rms_curr = rms_db[start_idx_curr:end_idx_curr]
                
                if len(local_rms_curr) > 0:
                    print(f"  - RMS Range: {np.max(local_rms_curr) - np.min(local_rms_curr):.4f} dB")
                
                print(f"\nNew Point @ {point:.2f}s:")
                print(f"  - Importance Score: {point_importance.get(point, 0):.4f}")
                
                idx_new = np.argmin(np.abs(times - point))
                start_idx_new = max(0, idx_new - window_frames)
                end_idx_new = min(len(rms_db), idx_new + window_frames)
                local_rms_new = rms_db[start_idx_new:end_idx_new]
                
                if len(local_rms_new) > 0:
                    print(f"  - RMS Range: {np.max(local_rms_new) - np.min(local_rms_new):.4f} dB")
                
                print(f"\nDECISION: Replacing current last with new point (higher importance)")
                print("="*80 + "\n")
                
                segment_points[-1] = point
                current_last = point
        
        # Add end boundary if it's far enough
        end_boundary = duration - exclude_end_seconds
        last_point = segment_points[-1]
        
        if end_boundary - last_point >= min_segment_gap:
            segment_points.append(end_boundary)
        else:
            # Check if end boundary is better? Usually we just clamp.
            # But let's stick to original logic: if too close, replace if closer to end?
            # Original logic: "Replace last point with end boundary if it's closer to the end"
            # Maybe better to just keep the detected peak if it's important?
            # User wants precision. Let's keep the detected peak if it's not the start boundary.
            pass
            
        # Ensure start/end structure is clean
        if segment_points[0] != exclude_start_seconds:
             segment_points.insert(0, exclude_start_seconds)
        if segment_points[-1] < (duration - exclude_end_seconds - 1.0): # Allow small slack
             segment_points.append(duration - exclude_end_seconds)

    else:
        segment_points = [exclude_start_seconds, duration - exclude_end_seconds]
    
    # Final robust verification loop to ensure no gaps < 5s remain
    # (The previous loop handled valid replacements, but let's double check)
    final_segment_points = [segment_points[0]]
    for point in segment_points[1:]:
        if point - final_segment_points[-1] >= min_segment_gap:
            final_segment_points.append(point)
        else:
             curr_imp = get_importance(point)
             prev_imp = get_importance(final_segment_points[-1])
             
             if final_segment_points[-1] == exclude_start_seconds:
                 print("\n" + "="*80)
                 print(f"FINAL CHECK: Point too close to start boundary")
                 print("="*80)
                 print(f"Time Gap: {point - final_segment_points[-1]:.2f} seconds")
                 print(f"Start Boundary: {exclude_start_seconds:.2f}s (fixed)")
                 print(f"Point @ {point:.2f}s - SKIPPED (too close to start)")
                 print("="*80 + "\n")
                 pass
             elif point == (duration - exclude_end_seconds):
                 print("\n" + "="*80)
                 print(f"FINAL CHECK: End boundary close to previous segment")
                 print("="*80)
                 print(f"Time Gap: {point - final_segment_points[-1]:.2f} seconds")
                 print(f"Previous Point @ {final_segment_points[-1]:.2f}s")
                 print(f"End Boundary: {point:.2f}s (fixed)")
                 print("DECISION: Keeping previous point (strong peak preferred)")
                 print("="*80 + "\n")
                 pass
             elif curr_imp > prev_imp:
                 print("\n" + "="*80)
                 print(f"FINAL CHECK: Conflict resolved by importance")
                 print("="*80)
                 print(f"Time Gap: {point - final_segment_points[-1]:.2f} seconds")
                 print(f"Previous @ {final_segment_points[-1]:.2f}s - Importance: {prev_imp:.4f}")
                 print(f"Current @ {point:.2f}s - Importance: {curr_imp:.4f}")
                 print("DECISION: Replacing previous with current (higher importance)")
                 print("="*80 + "\n")
                 final_segment_points[-1] = point
    
    segment_points = final_segment_points
    
    segments = []
    
    if len(segment_points) == 0:
        segments.append((0.0, duration))
    else:
        if segment_points[0] > 0.1:
            segments.append((0.0, segment_points[0]))
        
        for i in range(len(segment_points) - 1):
            if segment_points[i+1] - segment_points[i] > 0.1:
                segments.append((segment_points[i], segment_points[i+1]))
        
        if segment_points[-1] < duration - 0.1:
            segments.append((segment_points[-1], duration))
    
    print(f"Final segment count after filtering: {len(segments)} segments")
            
    # Optional: Logic for visualization if requested
    if inputs.get('create_plot', False) or inputs.get('return_visualization', False):
        try:
            rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=512)[0]
            rms_t = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=512)
            tempo, beat_times = _beat_times(y, sr)
            downbeats = _downbeats_from_beats(beat_times, duration=duration)
            
            fig = create_visualization(
                y, sr, rms_t, rms, beat_times, downbeats, 
                segment_points,
                audio_file=os.path.basename(local_audio_path)
            )
            
            if fig:
                plot_path = os.path.join(work_dir, 'analysis_plot.png')
                fig.savefig(plot_path)
                import matplotlib.pyplot as plt
                plt.close(fig)
                print(f"Visualization saved to {plot_path}")
        except Exception as e:
            print(f"Failed to create visualization: {e}")
    
    transcription_result = transcribe_audio(local_audio_path)
    lyrics = extract_lyrics_with_timestamps(transcription_result)
    lyrics = filter_noise_segments(lyrics)
    
    aligned_segments = align_segments_to_lyrics(segments, lyrics)
    
    segment_analyses = []
    for i, (start, end) in enumerate(aligned_segments):
        segment_features = analyze_segment_comprehensive(y, sr, start, end)
        
        segment_lyrics = []
        for lyric in lyrics:
            if start <= lyric['start_sec'] < end:
                segment_lyrics.append(lyric['text'])
        
        segment_text = ' '.join(segment_lyrics)
        
        # Find closest peak time to segment start to get sensitivity score
        sensitivity_score = 2  # Default to medium sensitivity
        if len(final_peak_times) > 0:
            closest_peak_idx = np.argmin(np.abs(final_peak_times - start))
            closest_peak_time = final_peak_times[closest_peak_idx]
            if abs(closest_peak_time - start) < 2.0:  # Within 2 seconds
                sensitivity_score = peak_sensitivity_map.get(closest_peak_time, 2)
        
        segment_analyses.append({
            'segment_number': i + 1,
            'start_sec': start,
            'end_sec': end,
            'lyrics': segment_text,
            'section_type': 'verse',
            'music_features': segment_features,
            'sensitivity': sensitivity_score
        })
    
    merged_segments = merge_similar_segments(segment_analyses, y, sr)
    
    track_avg_energy = np.mean([seg.get('music_features', {}).get('rms_mean', 0) for seg in merged_segments])
    
    repeated_sections = analyze_repetition_patterns(merged_segments, y, sr)
    
    for i, seg in enumerate(merged_segments):
        seg_features = seg.get('music_features', {})
        seg_features['duration'] = seg.get('end_sec', 0) - seg.get('start_sec', 0)
        seg_features['start_sec'] = seg.get('start_sec', 0)
        
        section_type = classify_section_type(
            seg_features,
            i,
            len(merged_segments),
            track_avg_energy,
            repeated_sections,
            seg.get('lyrics', '')
        )
        seg['section_type'] = section_type
    
    for i, seg in enumerate(merged_segments):
        seg['segment_number'] = i + 1
    
    output = create_final_output(merged_segments, lyrics, audio_features, y, sr)
    
    return {
        'status': 'success',
        'output': output,
        'job_dir': work_dir
    }

