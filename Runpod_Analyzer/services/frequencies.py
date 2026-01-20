
import librosa
import numpy as np
from scipy import signal
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks, savgol_filter
import soundfile as sf
import io
import logging
import os
from typing import List, Dict, Tuple, Optional, Any

# Optional matplotlib import
MATPLOTLIB_AVAILABLE = False
plt = None

def _import_matplotlib():
    global MATPLOTLIB_AVAILABLE, plt
    if not MATPLOTLIB_AVAILABLE:
        try:
            import matplotlib.pyplot as plt
            MATPLOTLIB_AVAILABLE = True
            return True
        except Exception as e:
            print(f"⚠️ Matplotlib not available: {e}")
            MATPLOTLIB_AVAILABLE = False
            plt = None
            return False
    return MATPLOTLIB_AVAILABLE

def _create_logger(name: str = "music_analyzer") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger

def load_audio(audio_path: str, sr: int = 22050) -> Tuple[np.ndarray, int]:
    try:
        y, sr = librosa.load(audio_path, sr=sr)
        y = librosa.util.normalize(y)
        return y, sr
    except Exception as e:
        # Fallback for bytes if passed (though type hint says str) or valid error
        raise ValueError(f"Failed to load audio file {audio_path}: {e}")

def load_audio_bytes(data: bytes, sr: int = 22050) -> Tuple[np.ndarray, int]:
    """Load and preprocess audio from bytes."""
    y, file_sr = sf.read(io.BytesIO(data), always_2d=False, dtype='float32')
    if y.ndim > 1:
        y = np.mean(y, axis=1)
    if file_sr != sr:
        y = librosa.resample(y, orig_sr=file_sr, target_sr=sr)
    y = y.astype(np.float32)
    y = librosa.util.normalize(y)
    return y, sr

def extract_audio_features(y: np.ndarray, sr: int) -> Dict:
    """
    Original feature extraction - kept for backward compatibility with audio_analyzer.py
    """
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
    
    rms = librosa.feature.rms(y=y)[0]
    spectral_centroids = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    spectral_rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr)[0]
    spectral_bandwidth = librosa.feature.spectral_bandwidth(y=y, sr=sr)[0]
    zero_crossing_rate = librosa.feature.zero_crossing_rate(y)[0]
    
    mfccs = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
    chroma = librosa.feature.chroma_stft(y=y, sr=sr)
    
    # Handle potential errors with tonnetz if audio is too short or silent
    try:
        harmonic = librosa.effects.harmonic(y)
        tonnetz = librosa.feature.tonnetz(y=harmonic, sr=sr)
    except:
        tonnetz = np.zeros((6, chroma.shape[1]))
    
    y_harmonic, y_percussive = librosa.effects.hpss(y)
    mean_harmonic = np.mean(np.abs(y_harmonic))
    mean_percussive = np.mean(np.abs(y_percussive))
    harmonic_ratio = mean_harmonic / (mean_harmonic + mean_percussive + 1e-10)
    
    key, mode = estimate_key(y, sr)
    
    return {
        'tempo_bpm': float(tempo),
        'rms': rms.tolist(),
        'spectral_centroid': spectral_centroids.tolist(),
        'spectral_rolloff': spectral_rolloff.tolist(),
        'spectral_bandwidth': spectral_bandwidth.tolist(),
        'zero_crossing_rate': zero_crossing_rate.tolist(),
        'mfcc': mfccs.tolist(),
        'chroma': chroma.tolist(),
        'tonnetz': tonnetz.tolist(),
        'harmonic_ratio': float(harmonic_ratio),
        'key': key,
        'mode': mode,
        'beats': beats.tolist() if isinstance(beats, np.ndarray) else beats
    }

def extract_music_features(
    audio_data: np.ndarray,
    sample_rate: int,
    window_size: int = 1024,
    hop_length: int = 512
) -> Dict[str, Any]:
    """Extract comprehensive music features (New version from music_analyzer saved)."""
    spectral_centroids = librosa.feature.spectral_centroid(y=audio_data, sr=sample_rate)[0]
    spectral_rolloff = librosa.feature.spectral_rolloff(y=audio_data, sr=sample_rate)[0]
    spectral_bandwidth = librosa.feature.spectral_bandwidth(y=audio_data, sr=sample_rate)[0]
    
    mfccs = librosa.feature.mfcc(y=audio_data, sr=sample_rate, n_mfcc=13)
    
    tempo, beats = librosa.beat.beat_track(y=audio_data, sr=sample_rate)
    onset_frames = librosa.onset.onset_detect(y=audio_data, sr=sample_rate)
    onset_times = librosa.frames_to_time(onset_frames, sr=sample_rate)
    
    chroma = librosa.feature.chroma_stft(y=audio_data, sr=sample_rate)
    chroma_mean = np.mean(chroma, axis=1)
    
    try:
        tonnetz = librosa.feature.tonnetz(y=audio_data, sr=sample_rate)
        tonnetz_mean = np.mean(tonnetz, axis=1)
    except:
        tonnetz = np.zeros((6, chroma.shape[1]))
        tonnetz_mean = np.zeros(6)
    
    zcr = librosa.feature.zero_crossing_rate(audio_data)[0]
    rms = librosa.feature.rms(y=audio_data)[0]
    
    global_features = {
        "tempo": float(tempo),
        "duration": len(audio_data) / sample_rate,
        "sample_rate": sample_rate,
        "mean_spectral_centroid": float(np.mean(spectral_centroids)),
        "mean_spectral_rolloff": float(np.mean(spectral_rolloff)),
        "mean_spectral_bandwidth": float(np.mean(spectral_bandwidth)),
        "mean_zcr": float(np.mean(zcr)),
        "mean_rms": float(np.mean(rms)),
        "chroma_mean": chroma_mean.tolist(),
        "tonnetz_mean": tonnetz_mean.tolist(),
        "num_beats": len(beats),
        "num_onsets": len(onset_times)
    }
    
    segment_features = {
        "spectral_centroids": spectral_centroids.tolist(),
        "spectral_rolloff": spectral_rolloff.tolist(),
        "spectral_bandwidth": spectral_bandwidth.tolist(),
        "mfccs": mfccs.tolist(),
        "zcr": zcr.tolist(),
        "rms": rms.tolist(),
        "chroma": chroma.tolist(),
        "tonnetz": tonnetz.tolist(),
        "beats": beats.tolist(),
        "onset_times": onset_times.tolist()
    }
    
    return {
        "global_features": global_features,
        "segment_features": segment_features,
        "extraction_parameters": {
            "window_size": window_size,
            "hop_length": hop_length,
            "n_mfcc": 13
        }
    }

def estimate_key(y: np.ndarray, sr: int) -> Tuple[str, str]:
    chroma = librosa.feature.chroma_stft(y=y, sr=sr)
    chroma_mean = np.mean(chroma, axis=1)
    
    key_names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    key_idx = np.argmax(chroma_mean)
    key = key_names[key_idx]
    
    mode = 'major' if chroma_mean[key_idx] > np.mean(chroma_mean) else 'minor'
    
    return key, mode

def _beat_times(y, sr):
    """Extract beat times and tempo from audio."""
    tempo, bt = librosa.beat.beat_track(y=y, sr=sr, units="time")
    return tempo, np.asarray(bt)

def _extend_downbeats_to_edges(downbeats, duration):
    """Extend downbeat grid to cover full audio duration."""
    if len(downbeats) == 0:
        return np.array([0.0, duration])
    db = np.asarray(downbeats, dtype=float)
    bar = np.median(np.diff(db)) if len(db) > 1 else (duration / max(1, round(duration / 2.0)))
    t = db[0]
    back = []
    while t - bar > 0:
        t -= bar
        back.append(t)
    if t > 0:
        back.append(0.0)
    fwd = list(db)
    t = db[-1]
    while t + bar < duration:
        t += bar
        fwd.append(t)
    if fwd[-1] < duration:
        fwd.append(duration)
    grid = np.array(sorted(back) + fwd, dtype=float)
    grid = grid[np.r_[True, np.diff(grid) > 1e-3]]
    return grid

def _downbeats_from_beats(beat_times, prefer=(4,3), duration=None):
    """Extract downbeats from beat times using stable bar duration."""
    if len(beat_times) < 4:
        return np.array(beat_times)
    best_k, best_score, best = 4, -1e9, beat_times[::4]
    for k in prefer:
        cand = beat_times[::k]
        if len(cand) > 2:
            score = -np.std(np.diff(cand))
            if score > best_score:
                best_k, best_score, best = k, score, cand
    db = np.asarray(best)
    if duration is None:
        return db
    return _extend_downbeats_to_edges(db, duration)

def extract_multi_features(y, sr, hop_length=512, window_size=2048):
    """Extract multiple audio features for enhanced segmentation."""
    chroma = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=hop_length, n_fft=window_size)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, hop_length=hop_length, n_mfcc=13, n_fft=window_size)
    spectral_centroid = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=hop_length, n_fft=window_size)[0]
    spectral_rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr, hop_length=hop_length, n_fft=window_size)[0]
    rms = librosa.feature.rms(y=y, frame_length=window_size, hop_length=hop_length)[0]
    
    times = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=sr, hop_length=hop_length)
    
    return {
        'chroma': chroma,
        'mfcc': mfcc,
        'spectral_centroid': spectral_centroid,
        'spectral_rolloff': spectral_rolloff,
        'rms': rms,
        'times': times
    }

def compute_self_similarity_matrix(features, metric='cosine', lag=None):
    """Compute self-similarity matrix for repetition detection."""
    if features.ndim == 1:
        features = features.reshape(1, -1)
    elif features.ndim == 2:
        features = features.T
    
    n = features.shape[0]
    similarity = np.zeros((n, n))
    
    if lag is None:
        lag = n
    
    for i in range(n):
        for j in range(max(0, i-lag), min(n, i+lag+1)):
            if metric == 'cosine':
                dot_product = np.dot(features[i], features[j])
                norm_i = np.linalg.norm(features[i])
                norm_j = np.linalg.norm(features[j])
                sim = dot_product / (norm_i * norm_j + 1e-8)
            else:
                sim = 1.0 - np.linalg.norm(features[i] - features[j]) / (np.linalg.norm(features[i]) + np.linalg.norm(features[j]) + 1e-8)
            similarity[i, j] = sim
            similarity[j, i] = sim
    
    return similarity

def detect_novelty_curve(similarity_matrix, kernel_size=16):
    """Detect novelty in self-similarity matrix using checkerboard kernel."""
    n = similarity_matrix.shape[0]
    novelty = np.zeros(n)
    
    kernel = np.ones((kernel_size, kernel_size))
    kernel[:kernel_size//2, :kernel_size//2] = -1
    kernel[kernel_size//2:, kernel_size//2:] = -1
    
    half_kernel = kernel_size // 2
    
    for i in range(half_kernel, n - half_kernel):
        window = similarity_matrix[i-half_kernel:i+half_kernel, i-half_kernel:i+half_kernel]
        if window.shape == kernel.shape:
            novelty[i] = np.sum(window * kernel)
    
    return novelty

def detect_novelty_peaks(novelty_curve, times, prominence_threshold=None, distance_frames=None):
    """Detect peaks in novelty curve."""
    if prominence_threshold is None:
        prominence_threshold = np.std(novelty_curve) * 0.5
    
    if distance_frames is None:
        distance_frames = max(1, len(novelty_curve) // 50)
    
    peaks, properties = find_peaks(
        novelty_curve,
        height=np.median(novelty_curve) + prominence_threshold,
        distance=distance_frames,
        prominence=prominence_threshold
    )
    
    peak_times = times[peaks]
    peak_scores = novelty_curve[peaks]
    
    return peaks, peak_times, peak_scores, properties

def detect_harmonic_changes(chroma_features, times, threshold=0.3):
    """Detect harmonic changes using chroma distance."""
    n_frames = chroma_features.shape[1]
    chroma_mean = np.mean(chroma_features, axis=0)
    
    harmonic_changes = []
    prev_chroma = chroma_mean[0]
    
    for i in range(1, n_frames):
        curr_chroma = chroma_mean[i]
        distance = np.linalg.norm(curr_chroma - prev_chroma)
        
        if distance > threshold:
            harmonic_changes.append({
                'time': times[i],
                'frame': i,
                'distance': distance
            })
            prev_chroma = curr_chroma
    
    return harmonic_changes

def adaptive_threshold_improved(feature_curve, window_size_frames, percentile=75):
    """Compute adaptive threshold using local statistics."""
    n = len(feature_curve)
    thresholds = np.zeros(n)
    
    half_window = window_size_frames // 2
    
    for i in range(n):
        start_idx = max(0, i - half_window)
        end_idx = min(n, i + half_window)
        window = feature_curve[start_idx:end_idx]
        
        if len(window) > 0:
            thresholds[i] = np.percentile(window, percentile)
        else:
            thresholds[i] = np.median(feature_curve)
    
    return thresholds

def identify_repeated_sections(similarity_matrix, times, min_duration=8.0, similarity_threshold=0.7):
    """Identify repeated sections using self-similarity matrix."""
    n = similarity_matrix.shape[0]
    min_frames = int(min_duration * len(times) / times[-1])
    
    repeated_sections = []
    
    for i in range(n - min_frames):
        for j in range(i + min_frames, n - min_frames):
            section_similarity = np.mean(similarity_matrix[i:i+min_frames, j:j+min_frames])
            
            if section_similarity > similarity_threshold:
                repeated_sections.append({
                    'start1': times[i],
                    'end1': times[i + min_frames],
                    'start2': times[j],
                    'end2': times[j + min_frames],
                    'similarity': section_similarity
                })
    
    return repeated_sections

def detect_music_segments_precise(
    y, sr,
    min_peaks=2,
    max_peaks=None,
    window_size=1024,
    hop_length=512,
    min_gap_seconds=4.0,
    short_ma_sec=1.00,
    long_ma_sec=5.00,
    include_boundaries=True,
    tempo_hint=None,
    use_multi_feature=False
):
    """
    Detect precise musical segments primarily based on RMS energy shifts.
    RMS energy shifts relative to average are the main determinant.
    Multi-feature analysis (chroma, MFCC, novelty) is optional and secondary.
    """
    print(f"Loading audio - Duration: {len(y)/sr:.2f} seconds, Sample rate: {sr} Hz")
    duration = len(y) / sr

    rms = librosa.feature.rms(y=y, frame_length=window_size, hop_length=hop_length)[0]
    rms_db = librosa.amplitude_to_db(rms, ref=np.max)
    rms_db = np.nan_to_num(rms_db, nan=np.min(rms_db))

    smoothed_db = gaussian_filter1d(rms_db, sigma=1.5)
    
    multi_features = None
    novelty_peaks = None
    harmonic_changes = None
    
    if use_multi_feature:
        print("Extracting multi-feature analysis...")
        multi_features = extract_multi_features(y, sr, hop_length=hop_length, window_size=window_size)
        
        chroma_features = multi_features['chroma']
        mfcc_features = multi_features['mfcc']
        feature_times = multi_features['times']
        
        print("Computing self-similarity matrix...")
        max_frames = min(500, chroma_features.shape[1])
        chroma_subset = chroma_features[:, :max_frames] if chroma_features.shape[1] > max_frames else chroma_features
        mfcc_subset = mfcc_features[:, :max_frames] if mfcc_features.shape[1] > max_frames else mfcc_features
        
        chroma_sim = compute_self_similarity_matrix(chroma_subset, metric='cosine')
        mfcc_sim = compute_self_similarity_matrix(mfcc_subset, metric='cosine')
        
        print("Detecting novelty curves...")
        kernel_size = max(8, int(2.0 * sr / hop_length))
        chroma_novelty_subset = detect_novelty_curve(chroma_sim, kernel_size=kernel_size)
        mfcc_novelty_subset = detect_novelty_curve(mfcc_sim, kernel_size=kernel_size)
        
        if chroma_features.shape[1] > max_frames:
            scale_factor = chroma_features.shape[1] / max_frames
            chroma_novelty = np.zeros(chroma_features.shape[1])
            mfcc_novelty = np.zeros(mfcc_features.shape[1])
            for i in range(chroma_features.shape[1]):
                idx = min(int(i / scale_factor), len(chroma_novelty_subset) - 1)
                chroma_novelty[i] = chroma_novelty_subset[idx]
                mfcc_novelty[i] = mfcc_novelty_subset[idx]
        else:
            chroma_novelty = chroma_novelty_subset
            mfcc_novelty = mfcc_novelty_subset
        
        combined_novelty = 0.6 * chroma_novelty + 0.4 * mfcc_novelty
        combined_novelty = gaussian_filter1d(combined_novelty, sigma=2.0)
        
        min_gap_frames_novelty = max(1, int(min_gap_seconds * sr / hop_length))
        novelty_prominence = np.std(combined_novelty) * 0.6
        
        try:
            novelty_peak_indices, novelty_peak_times, novelty_peak_scores, _ = detect_novelty_peaks(
                combined_novelty, feature_times,
                prominence_threshold=novelty_prominence,
                distance_frames=min_gap_frames_novelty
            )
            novelty_peaks = list(zip(novelty_peak_times, novelty_peak_scores))
            print(f"Detected {len(novelty_peaks)} novelty-based segment boundaries")
        except Exception as e:
            print(f"Novelty detection failed: {e}")
            novelty_peaks = []
        
        print("Detecting harmonic changes...")
        try:
            harmonic_changes = detect_harmonic_changes(chroma_features, feature_times, threshold=0.25)
            print(f"Detected {len(harmonic_changes)} harmonic change points")
        except Exception as e:
            print(f"Harmonic change detection failed: {e}")
            harmonic_changes = []

    def moving_average(x, win):
        win = max(1, int(win))
        kernel = np.ones(win, dtype=float) / float(win)
        return np.convolve(x, kernel, mode='same')

    short_frames = max(1, int(round(short_ma_sec * sr / hop_length)))
    long_frames = max(short_frames + 1, int(round(long_ma_sec * sr / hop_length)))
    ma_short = moving_average(smoothed_db, short_frames)
    ma_long = moving_average(smoothed_db, long_frames)

    L = len(smoothed_db)
    times = librosa.frames_to_time(np.arange(L), sr=sr, hop_length=hop_length)

    def robust_z(x):
        x = np.asarray(x)
        med = np.median(x)
        mad = np.median(np.abs(x - med)) + 1e-8
        return (x - med) / (1.4826 * mad)

    score = ma_short - ma_long
    score_z = robust_z(score)
    score_z = gaussian_filter1d(score_z, sigma=1.0)
    
    rms_mean = np.mean(rms_db)
    rms_std = np.std(rms_db)
    
    window_seconds = 5.0
    window_frames = max(1, int(window_seconds * sr / hop_length))
    
    rms_changes = np.abs(np.diff(rms_db))
    rms_changes_padded = np.concatenate([[rms_changes[0]], rms_changes])
    
    rms_volatility = np.zeros(len(rms_db))
    rms_change_windows = []
    
    for i in range(len(rms_db)):
        start_idx = max(0, i - window_frames // 2)
        end_idx = min(len(rms_db), i + window_frames // 2)
        window_changes = rms_changes_padded[start_idx:end_idx]
        
        if len(window_changes) > 0:
            rms_of_changes = np.sqrt(np.mean(window_changes ** 2))
            rms_volatility[i] = rms_of_changes
            rms_change_windows.append({
                'center_idx': i,
                'time': times[i],
                'rms_volatility': rms_of_changes,
                'start_idx': start_idx,
                'end_idx': end_idx
            })
    
    avg_rms_volatility = np.mean(rms_volatility)
    std_rms_volatility = np.std(rms_volatility)
    
    significant_transitions = []
    
    for window_info in rms_change_windows:
        if window_info['rms_volatility'] > (avg_rms_volatility + 0.5 * std_rms_volatility):
            start_idx = window_info['start_idx']
            end_idx = window_info['end_idx']
            window_rms = rms_db[start_idx:end_idx]
            window_times = times[start_idx:end_idx]
            
            if len(window_rms) < 3:
                continue
            
            rms_min_idx = np.argmin(window_rms)
            rms_max_idx = np.argmax(window_rms)
            
            if rms_min_idx < rms_max_idx:
                transition_start = window_rms[rms_min_idx]
                transition_end = window_rms[rms_max_idx]
                transition_range = window_times[rms_min_idx:rms_max_idx+1]
                transition_values = window_rms[rms_min_idx:rms_max_idx+1]
            else:
                transition_start = window_rms[rms_max_idx]
                transition_end = window_rms[rms_min_idx]
                transition_range = window_times[rms_max_idx:rms_min_idx+1]
                transition_values = window_rms[rms_max_idx:rms_min_idx+1]
            
            transition_magnitude = abs(transition_end - transition_start)
            
            if transition_magnitude > (rms_std * 0.3) and len(transition_range) > 1:
                midpoint_value = (transition_start + transition_end) / 2.0
                midpoint_idx = np.argmin(np.abs(transition_values - midpoint_value))
                t_half = transition_range[midpoint_idx]
                
                significant_transitions.append({
                    'time': t_half,
                    'center_time': window_info['time'],
                    'volatility': window_info['rms_volatility'],
                    'magnitude': transition_magnitude,
                    'start_value': transition_start,
                    'end_value': transition_end,
                    'is_increase': transition_end > transition_start
                })
    
    rms_shift_from_mean = rms_db - rms_mean
    rms_shift_smoothed = gaussian_filter1d(rms_shift_from_mean, sigma=2.0)
    rms_shift_z = robust_z(rms_shift_smoothed)
    
    combined_score = 0.7 * score_z + 0.3 * rms_shift_z
    combined_score = gaussian_filter1d(combined_score, sigma=1.0)
    
    print(f"Detected {len(significant_transitions)} significant RMS transitions using 5-second volatility analysis")

    def adaptive_threshold(score_z, rms_db, times):
        window_size_frames = max(10, int(5.0 * sr / hop_length))
        adaptive_thr = adaptive_threshold_improved(score_z, window_size_frames, percentile=75)
        base_thr = np.median(adaptive_thr)
        
        rms_mean_val = np.mean(rms_db)
        rms_shift_abs = np.abs(rms_db - rms_mean_val)
        significant_shifts = rms_shift_abs > (rms_std * 0.5)
        
        if np.any(significant_shifts):
            shift_thr = np.median(score_z[significant_shifts]) + 0.3 * np.std(score_z[significant_shifts])
            base_thr = min(base_thr, shift_thr)
        
        return base_thr

    thr = adaptive_threshold(combined_score, rms_db, times)

    # Calculate tempo internally, ignore hint if we want to be pure, or use hint if provided
    if tempo_hint:
         tempo = tempo_hint
    else:
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr, hop_length=hop_length)
        try:
            tempo = float(tempo)
        except Exception:
            tempo = float(np.asarray(tempo).reshape(-1)[0]) if np.size(tempo) else 0.0
    
    if tempo <= 0:
        min_dist_frames = max(1, int(0.5 * sr / hop_length))
    else:
        seconds_per_beat = 60.0 / tempo
        min_dist_frames = max(1, int(0.3 * float(seconds_per_beat) * sr / hop_length))

    min_gap_frames = max(1, int(min_gap_seconds * sr / hop_length))
    min_dist_frames = max(min_dist_frames, min_gap_frames)

    def find_peaks_multi_level(score_z, times, rms_db, base_thr, significant_transitions):
        all_peaks = []
        
        rms_mean_val = np.mean(rms_db)
        rms_std_val = np.std(rms_db)
        rms_shift = np.abs(rms_db - rms_mean_val)
        significant_shift_mask = rms_shift > (rms_std_val * 0.3)
        
        transition_times = [t['time'] for t in significant_transitions]
        transition_mask = np.zeros(len(times), dtype=bool)
        for trans_time in transition_times:
            closest_idx = np.argmin(np.abs(times - trans_time))
            if closest_idx < len(transition_mask):
                transition_mask[closest_idx] = True
        
        peaks1, props1 = find_peaks(
            score_z,
            height=base_thr,
            distance=min_dist_frames,
            prominence=np.std(score_z) * 0.7
        )
        for p in peaks1:
            if (significant_shift_mask[p] or transition_mask[p] or times[p] > 10.0) and times[p] < duration - 10.0:
                all_peaks.append((p, score_z[p], 1.0))
        
        # Add negative peaks (drops)
        peaks_neg, props_neg = find_peaks(
            -score_z,
            height=base_thr * 0.8,
            distance=min_dist_frames,
            prominence=np.std(score_z) * 0.7
        )
        for p in peaks_neg:
            if times[p] > 10.0 and times[p] < duration - 10.0:
                 if all(abs(times[p] - times[existing_p]) >= min_gap_seconds for existing_p, _, _ in all_peaks):
                      all_peaks.append((p, abs(score_z[p]), 0.9))

        peaks2, props2 = find_peaks(
            score_z,
            height=base_thr * 0.6,
            distance=max(1, min_dist_frames // 2),
            prominence=np.std(score_z) * 0.4
        )
        for p in peaks2:
            if ((significant_shift_mask[p] or transition_mask[p] or times[p] > 10.0) and 
                times[p] < duration - 10.0 and
                all(abs(times[p] - times[existing_p]) >= min_gap_seconds 
                   for existing_p, _, _ in all_peaks)):
                all_peaks.append((p, score_z[p], 0.8))
        
        for trans in significant_transitions:
            trans_time = trans['time']
            if trans_time > 10.0 and trans_time < duration - 10.0:
                trans_frame = np.argmin(np.abs(times - trans_time))
                if trans_frame < len(score_z):
                    closest_existing = min([abs(trans_time - times[p]) for p, _, _ in all_peaks], default=float('inf'))
                    if closest_existing > min_gap_seconds:
                        all_peaks.append((trans_frame, score_z[trans_frame], trans['magnitude'] / (rms_std_val + 1e-8)))
        
        rms_shift_peaks, _ = find_peaks(
            rms_shift,
            height=rms_std_val * 0.4,
            distance=max(1, min_dist_frames // 2),
            prominence=rms_std_val * 0.25
        )
        for p in rms_shift_peaks:
            if times[p] > 10.0 and times[p] < duration - 10.0:
                if all(abs(times[p] - times[existing_p]) >= min_gap_seconds 
                       for existing_p, _, _ in all_peaks):
                    all_peaks.append((p, score_z[p] if p < len(score_z) else 0, 0.6))
        
        return all_peaks

    all_peaks = find_peaks_multi_level(combined_score, times, rms_db, thr, significant_transitions)
    
    def dual_analysis_approach(peaks, times, duration, score_z, rms_db):
        if not peaks:
            return min_peaks, [], [], []
        
        peaks_with_confidence = [(p, s, l, s * l) for p, s, l in peaks]
        peaks_with_confidence.sort(key=lambda x: x[3], reverse=True)
        
        def get_tempo_peaks(score_z, rms_db, times, duration):
            # Recalculate tempo specifically for this purpose if needed
            t_val = tempo if tempo > 0 else 120.0
            
            if t_val > 0:
                seconds_per_beat = 60.0 / t_val
                # Use 16 beats (4 bars) for structural segmentation instead of 4 beats (1 bar)
                phrase_length = max(min_gap_seconds, seconds_per_beat * 16)
            else:
                phrase_length = max(min_gap_seconds, 6.0)
            
            tempo_based_count = max(4, int(duration / phrase_length))
            
            tempo_peaks = []
            
            for p, s, l, conf in peaks_with_confidence:
                if len(tempo_peaks) >= tempo_based_count:
                    break
                t = times[p]
                if all(abs(t - times[existing_p]) >= phrase_length for existing_p, _, _, _ in tempo_peaks):
                    tempo_peaks.append((p, s, l, conf))
            
            return tempo_peaks, t_val, phrase_length
        
        tempo_peaks, tempo_val, phrase_length = get_tempo_peaks(score_z, rms_db, times, duration)
        
        def detect_segments_ma_gap(score_z, rms_db, times, duration, ma_short, ma_long, significant_transitions):
            window_size = 5.0
            window_frames = int(window_size * sr / hop_length)
            overlap_frames = window_frames // 2
            
            transition_times = sorted([t['time'] for t in significant_transitions])
            
            segments = []
            segment_starts = []
            
            for trans_time in transition_times:
                if trans_time > 10.0 and trans_time < duration - 10.0:
                    if not segment_starts or abs(trans_time - segment_starts[-1]) > min_gap_seconds:
                        segments.append({
                            'time': trans_time,
                            'source': 'rms_volatility_transition',
                            'confidence': 1.0
                        })
                        segment_starts.append(trans_time)
            
            for start_idx in range(0, len(times) - window_frames, overlap_frames):
                end_idx = min(start_idx + window_frames, len(times) - 1)
                
                if end_idx - start_idx < window_frames // 2:
                    continue
                
                window_rms = rms_db[start_idx:end_idx]
                window_times = times[start_idx:end_idx]
                
                if len(window_rms) < 10:
                    continue
                
                window_rms_changes = np.abs(np.diff(window_rms))
                rms_of_changes = np.sqrt(np.mean(window_rms_changes ** 2))
                global_avg_volatility = np.sqrt(np.mean(np.abs(np.diff(rms_db)) ** 2))
                
                if rms_of_changes > (global_avg_volatility * 1.2):
                    rms_min_idx = np.argmin(window_rms)
                    rms_max_idx = np.argmax(window_rms)
                    
                    if rms_min_idx < rms_max_idx:
                        transition_start = window_rms[rms_min_idx]
                        transition_end = window_rms[rms_max_idx]
                        transition_range = window_times[rms_min_idx:rms_max_idx+1]
                        transition_values = window_rms[rms_min_idx:rms_max_idx+1]
                    else:
                        transition_start = window_rms[rms_max_idx]
                        transition_end = window_rms[rms_min_idx]
                        transition_range = window_times[rms_max_idx:rms_min_idx+1]
                        transition_values = window_rms[rms_max_idx:rms_min_idx+1]
                    
                    transition_magnitude = abs(transition_end - transition_start)
                    
                    if transition_magnitude > (np.std(rms_db) * 0.25) and len(transition_range) > 1:
                        midpoint_value = (transition_start + transition_end) / 2.0
                        midpoint_idx = np.argmin(np.abs(transition_values - midpoint_value))
                        t_half = transition_range[midpoint_idx]
                        
                        if t_half > 10.0 and t_half < duration - 10.0:
                            if not segment_starts or abs(t_half - segment_starts[-1]) > min_gap_seconds:
                                segments.append({
                                    'time': t_half,
                                    'source': 'sliding_window_volatility',
                                    'confidence': min(1.0, transition_magnitude / (np.std(rms_db) + 1e-8))
                                })
                                segment_starts.append(t_half)
            
            segments.sort(key=lambda x: x['time'])
            
            return segments
            
            segments = []
            segment_starts = [0]
            
            segments.append({
                'time': 0.0,
                'ma_short_gap': 0,
                'ma_long_gap': 0,
                'ma_divergence': 0,
                'combined_gap': 0,
                'window_start': 0.0,
                'window_end': window_size,
                'is_first_segment': True
            })
            
            for start_idx in range(0, len(times), window_frames):
                end_idx = min(start_idx + window_frames, len(times) - 1)
                
                if end_idx - start_idx < window_frames // 2:
                    continue
                
                window_ma_short = ma_short[start_idx:end_idx]
                window_ma_long = ma_long[start_idx:end_idx]
                window_times = times[start_idx:end_idx]
                
                if len(window_ma_short) < 10:
                    continue
                
                ma_short_max_idx = np.argmax(window_ma_short)
                ma_short_min_idx = np.argmin(window_ma_short)
                ma_long_max_idx = np.argmax(window_ma_long)
                ma_long_min_idx = np.argmin(window_ma_long)
                
                ma_short_gap = window_ma_short[ma_short_max_idx] - window_ma_short[ma_short_min_idx]
                ma_long_gap = window_ma_long[ma_long_max_idx] - window_ma_long[ma_long_min_idx]
                
                ma_divergence = np.mean(np.abs(window_ma_short - window_ma_long))
                
                ma_short_changes = np.abs(np.diff(window_ma_short))
                ma_long_changes = np.abs(np.diff(window_ma_long))
                ma_combined_changes = 0.7 * ma_short_changes + 0.3 * ma_long_changes
                
                local_rms_mean = np.mean(rms_db[start_idx:end_idx])
                local_rms_shift = np.abs(local_rms_mean - np.mean(rms_db))
                local_rms_std = np.std(rms_db[start_idx:end_idx])
                
                rms_shift_score = local_rms_shift / (np.std(rms_db) + 1e-8)
                
                combined_gap = 0.5 * ma_short_gap + 0.2 * ma_long_gap + 0.3 * rms_shift_score
                
                min_gap_threshold = 2.0
                min_rms_shift_threshold = 0.4
                
                local_energy = np.mean(rms_db[start_idx:end_idx])
                energy_factor = 1.0 if local_energy > np.percentile(rms_db, 50) else 0.7
                adjusted_gap_threshold = min_gap_threshold * energy_factor
                
                if combined_gap < adjusted_gap_threshold or rms_shift_score < min_rms_shift_threshold:
                    continue
                
                if len(ma_combined_changes) > 0:
                    max_change_idx = np.argmax(ma_combined_changes)
                    segment_time = window_times[max_change_idx + 1]
                    
                    if not segment_starts or abs(segment_time - segment_starts[-1]) > window_size * 0.8:
                        segments.append({
                            'time': segment_time,
                            'ma_short_gap': ma_short_gap,
                            'ma_long_gap': ma_long_gap,
                            'ma_divergence': ma_divergence,
                            'combined_gap': combined_gap,
                            'window_start': window_times[0],
                            'window_end': window_times[-1]
                        })
                        segment_starts.append(segment_time)
            
            segments.append({
                'time': times[-1],
                'ma_short_gap': 0,
                'ma_long_gap': 0,
                'ma_divergence': 0,
                'combined_gap': 0,
                'window_start': times[-1],
                'window_end': times[-1]
            })
            
            segments.sort(key=lambda x: x['time'])
            
            return segments
        
        segments = detect_segments_ma_gap(score_z, rms_db, times, duration, ma_short, ma_long, significant_transitions)
        
        def fit_segments_to_tempo_points(segments, tempo_peaks, times):
            tempo_times = [times[p] for p, s, l, conf in tempo_peaks]
            duration = times[-1]
            internal_tempo_times = [t for t in tempo_times if t > 1.0 and t < duration - 1.0]
            
            fitted_segments = []
            for i, seg in enumerate(segments[:-1]):
                seg_time = seg['time']
                
                if seg.get('is_first_segment', False) or seg_time == 0.0:
                    fitted_segments.append({
                        **seg,
                        'original_time': seg_time,
                        'fitted_to_tempo': False,
                        'is_first_segment': True
                    })
                    continue
                
                if internal_tempo_times:
                    closest_tempo_idx = np.argmin([abs(seg_time - t) for t in internal_tempo_times])
                    closest_tempo_time = internal_tempo_times[closest_tempo_idx]
                    
                    if abs(seg_time - closest_tempo_time) <= 5.0:
                        fitted_segments.append({
                             **seg,
                            'time': closest_tempo_time,
                            'original_time': seg_time,
                            'fitted_to_tempo': True
                        })
                    else:
                         fitted_segments.append({
                             **seg,
                            'time': seg_time,
                            'original_time': seg_time,
                            'fitted_to_tempo': False
                        })
                else:
                    fitted_segments.append({
                        **seg,
                        'time': seg_time,
                        'original_time': seg_time,
                        'fitted_to_tempo': False
                    })
            
            fitted_segments.append(segments[-1])
            return fitted_segments
        
        fitted_segments = fit_segments_to_tempo_points(segments, tempo_peaks, times)
        return len(tempo_peaks), tempo_peaks, fitted_segments, segments

    tempo_count, tempo_peaks, fitted_segments, volatility_segments = dual_analysis_approach(all_peaks, times, times[-1], score_z, rms_db)
    
    segments = volatility_segments
    
    selected_peaks = tempo_peaks
    
    for seg in volatility_segments:
        seg_time = seg.get('time', 0)
        if seg_time > 10.0 and seg_time < duration - 10.0:
            seg_frame = np.argmin(np.abs(times - seg_time))
            if seg_frame < len(combined_score):
                closest_existing = min([abs(seg_time - times[p]) for p, _, _, _ in selected_peaks], default=float('inf'))
                if closest_existing > min_gap_seconds:
                    confidence = seg.get('confidence', 0.8)
                    selected_peaks.append((seg_frame, combined_score[seg_frame], confidence, combined_score[seg_frame] * confidence))
    
    if use_multi_feature and novelty_peaks:
        print("Integrating novelty-based boundaries (secondary to RMS energy)...")
        novelty_times = [t for t, _ in novelty_peaks]
        
        for novelty_time, novelty_score in novelty_peaks:
            novelty_frame = np.argmin(np.abs(times - novelty_time))
            
            if novelty_time > 10.0 and novelty_time < times[-1] - 10.0:
                closest_existing = min([abs(novelty_time - times[p]) for p, _, _, _ in selected_peaks], default=float('inf'))
                
                if closest_existing > 4.0:
                    selected_peaks.append((novelty_frame, combined_score[novelty_frame] if novelty_frame < len(combined_score) else 0, novelty_score * 0.3, novelty_score * 0.3))
        
        if harmonic_changes:
            print("Integrating harmonic change boundaries (secondary to RMS energy)...")
            for hc in harmonic_changes:
                hc_time = hc['time']
                if hc_time > 10.0 and hc_time < times[-1] - 10.0:
                    hc_frame = np.argmin(np.abs(times - hc_time))
                    closest_existing = min([abs(hc_time - times[p]) for p, _, _, _ in selected_peaks], default=float('inf'))
                    
                    if closest_existing > 3.5:
                        hc_score = combined_score[hc_frame] if hc_frame < len(combined_score) else 0
                        selected_peaks.append((hc_frame, hc_score, hc['distance'] * 0.2, hc_score * hc['distance'] * 0.2))

    exclude_start_seconds = 10.0
    exclude_end_seconds = 10.0
    
    filtered_peaks = []
    for p, s, l, conf in selected_peaks:
        peak_time = times[p]
        if peak_time >= exclude_start_seconds and peak_time <= (duration - exclude_end_seconds):
            filtered_peaks.append((p, s, l, conf))
    
    selected_peaks = filtered_peaks
    
    if include_boundaries:
        if not selected_peaks or times[selected_peaks[0][0]] > exclude_start_seconds:
            start_frame = np.argmin(np.abs(times - exclude_start_seconds))
            selected_peaks.insert(0, (start_frame, combined_score[start_frame] if start_frame < len(combined_score) else 0, 1.0, 1.0))
        
        end_idx = np.argmin(np.abs(times - (duration - exclude_end_seconds)))
        if not selected_peaks or times[selected_peaks[-1][0]] < (duration - exclude_end_seconds):
            selected_peaks.append((end_idx, combined_score[end_idx] if end_idx < len(combined_score) else 0, 1.0, 1.0))

    peak_data = [(times[p], s, l, conf) for p, s, l, conf in selected_peaks]
    peak_data.sort(key=lambda x: x[0])
    
    peak_to_confidence = {peak_data[i][0]: peak_data[i][3] for i in range(len(peak_data))}
    
    unique_times, unique_indices = np.unique([p[0] for p in peak_data], return_index=True)
    unique_times = unique_times.tolist()
    
    merged_peaks = [unique_times[0]]
    merged_confidences = [peak_to_confidence.get(unique_times[0], 1.0)]
    
    for i in range(1, len(unique_times)):
        if unique_times[i] - merged_peaks[-1] >= min_gap_seconds:
            merged_peaks.append(unique_times[i])
            merged_confidences.append(peak_to_confidence.get(unique_times[i], 1.0))
        elif unique_times[i] - merged_peaks[-1] < min_gap_seconds and i < len(unique_times) - 1:
            merged_peaks[-1] = (merged_peaks[-1] + unique_times[i]) / 2.0
            conf1 = merged_confidences[-1]
            conf2 = peak_to_confidence.get(unique_times[i], 1.0)
            merged_confidences[-1] = max(conf1, conf2)
    
    if merged_peaks[-1] < duration - exclude_end_seconds:
        merged_peaks.append(duration - exclude_end_seconds)
        merged_confidences.append(1.0)
    
    final_peak_times = np.array(merged_peaks)
    final_peak_scores = np.interp(final_peak_times, times, combined_score) if len(combined_score) > 0 else np.ones(len(final_peak_times))
    final_peak_confidences = np.array(merged_confidences)

    return final_peak_times, final_peak_scores, times, rms_db[:L], ma_short, ma_long, combined_score, segments, final_peak_confidences

def classify_section_type(segment_features: Dict, segment_index: int, total_segments: int, 
                         track_avg_energy: float, repeated_sections: List[Dict] = None,
                         segment_lyrics: str = "") -> str:
    """Classify section type (intro, verse, chorus, bridge, outro) based on features."""
    if segment_index == 0:
        return "intro"
    if segment_index == total_segments - 1:
        return "outro"
    
    energy_level = segment_features.get('energy_level', 'medium')
    rms_mean = segment_features.get('rms_mean', 0.0)
    duration = segment_features.get('duration', 0.0) if 'duration' in segment_features else 0.0
    
    is_repeated = False
    if repeated_sections:
        for rep in repeated_sections:
            if (rep['start1'] <= segment_features.get('start_sec', 0) <= rep['end1'] or
                rep['start2'] <= segment_features.get('start_sec', 0) <= rep['end2']):
                is_repeated = True
                break
    
    energy_ratio = rms_mean / (track_avg_energy + 1e-8)
    
    lyric_density = len(segment_lyrics.split()) / (duration + 1e-8) if duration > 0 else 0
    
    if is_repeated and energy_ratio > 1.1:
        return "chorus"
    elif energy_ratio > 1.15 and lyric_density > 2.0:
        return "chorus"
    elif energy_ratio < 0.85 and segment_index > total_segments // 3 and segment_index < total_segments * 2 // 3:
        return "bridge"
    elif lyric_density < 0.5 and duration > 10.0:
        return "instrumental"
    else:
        return "verse"

def analyze_repetition_patterns(segments: List[Dict], y: np.ndarray, sr: int, 
                                hop_length: int = 512, window_size: int = 2048) -> List[Dict]:
    """Analyze repetition patterns to identify chorus sections."""
    if len(segments) < 2:
        return []
    
    print("Analyzing repetition patterns for chorus detection...")
    
    chroma_features = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=hop_length, n_fft=window_size)
    times = librosa.frames_to_time(np.arange(chroma_features.shape[1]), sr=sr, hop_length=hop_length)
    
    segment_features = []
    for seg in segments:
        start_sec = seg.get('start_sec', 0)
        end_sec = seg.get('end_sec', 0)
        
        start_frame = np.argmin(np.abs(times - start_sec))
        end_frame = np.argmin(np.abs(times - end_sec))
        
        if end_frame > start_frame:
            seg_chroma = chroma_features[:, start_frame:end_frame]
            seg_mean = np.mean(seg_chroma, axis=1)
            segment_features.append({
                'start_sec': start_sec,
                'end_sec': end_sec,
                'chroma_mean': seg_mean,
                'duration': end_sec - start_sec
            })
    
    repeated_sections = []
    min_similarity = 0.65
    
    for i in range(len(segment_features)):
        for j in range(i + 1, len(segment_features)):
            seg1 = segment_features[i]
            seg2 = segment_features[j]
            
            if abs(seg1['duration'] - seg2['duration']) / max(seg1['duration'], seg2['duration']) > 0.3:
                continue
            
            similarity = np.dot(seg1['chroma_mean'], seg2['chroma_mean']) / (
                np.linalg.norm(seg1['chroma_mean']) * np.linalg.norm(seg2['chroma_mean']) + 1e-8
            )
            
            if similarity > min_similarity:
                repeated_sections.append({
                    'start1': seg1['start_sec'],
                    'end1': seg1['end_sec'],
                    'start2': seg2['start_sec'],
                    'end2': seg2['end_sec'],
                    'similarity': similarity
                })
    
    print(f"Found {len(repeated_sections)} repeated section pairs")
    return repeated_sections

def analyze_segment_comprehensive(y: np.ndarray, sr: int, start_time: float, end_time: float) -> Dict:
    start_frame = librosa.time_to_frames(start_time, sr=sr)
    end_frame = librosa.time_to_frames(end_time, sr=sr)
    y_segment = y[start_frame:end_frame]
    
    if len(y_segment) == 0:
        return {}
    
    tempo, _ = librosa.beat.beat_track(y=y_segment, sr=sr)
    rms = librosa.feature.rms(y=y_segment)[0]
    spectral_centroid = librosa.feature.spectral_centroid(y=y_segment, sr=sr)[0]
    
    rms_mean = np.mean(rms)
    rms_std = np.std(rms)
    spectral_mean = np.mean(spectral_centroid)
    
    energy_level = "low" if rms_mean < np.percentile(rms, 33) else ("high" if rms_mean > np.percentile(rms, 67) else "medium")
    brightness = "bright" if spectral_mean > np.percentile(spectral_centroid, 67) else ("dark" if spectral_mean < np.percentile(spectral_centroid, 33) else "neutral")
    
    key, mode = estimate_key(y_segment, sr)
    
    beats_in_segment = int((end_time - start_time) * tempo / 60.0)
    
    harmonic_ratio = np.mean(np.abs(librosa.effects.harmonic(y_segment))) / (np.mean(np.abs(y_segment)) + 1e-10)
    character = "harmonic_dominant" if harmonic_ratio > 0.5 else "percussive_dominant"
    
    return {
        'tempo_bpm': float(tempo),
        'energy_level': energy_level,
        'spectral_brightness': brightness,
        'key': key,
        'mode': mode,
        'beat_count': beats_in_segment,
        'character': character,
        'rms_mean': float(rms_mean),
        'rms_std': float(rms_std),
        'spectral_centroid_mean': float(spectral_mean)
    }

def create_visualization(y, sr, rms_t, rms, beat_times, downbeats, segments, bar_novelty=None, audio_file="audio.wav", beat_energy_debug=None):
    """Create visualization for audio segmentation analysis"""
    if not _import_matplotlib():
        print("⚠️ Matplotlib not available, skipping visualization")
        return None
    
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(15, 12))

    rms_db = 20 * np.log10(rms + 1e-9)

    ax1.plot(rms_t, rms_db, 'b-', alpha=0.7, label='RMS Energy (dB)')

    if len(beat_times) > 0:
        for i, beat_time in enumerate(beat_times):
            ax1.axvline(x=beat_time, color='purple', alpha=0.3, linewidth=0.5, linestyle='--',
                       label='Beats' if i == 0 else "")

    if len(segments) > 0:
        for i, seg_time in enumerate(segments):
            ax1.axvline(x=seg_time, color='green', alpha=0.8, linewidth=2,
                       label='Segments' if i == 0 else "")
            ax1.text(seg_time, ax1.get_ylim()[1] * 0.9, f'S{i+1}',
                    ha='center', va='bottom', fontsize=8, color='green', weight='bold')

    ax1.set_ylabel('RMS Energy (dB)')
    ax1.set_title(f'Audio Segmentation - {os.path.basename(audio_file)}')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    if len(beat_times) > 0:
        beat_energy = np.interp(beat_times, rms_t, rms_db)
        ax2.scatter(beat_times, beat_energy, color='orange', s=30, alpha=0.6,
                   label='Beats', marker='|', linewidth=2)

        if len(downbeats) > 0:
            downbeat_energy = np.interp(downbeats, rms_t, rms_db)
            ax2.scatter(downbeats, downbeat_energy, color='purple', s=80, alpha=0.9,
                       label='Downbeats', marker='o', zorder=5)

        if len(segments) > 0:
            for seg_time in segments:
                ax2.axvline(x=seg_time, color='green', alpha=0.5, linewidth=1, linestyle='--')
    else:
        ax2.plot(rms_t, rms_db, 'b-', alpha=0.7, label='RMS Energy')

    ax2.set_ylabel('Energy (dB)')
    ax2.set_title('Beat Tracking')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    if beat_energy_debug and "beat_times" in beat_energy_debug:
        beat_times_energy = np.array(beat_energy_debug["beat_times"])
        beat_energy = np.array(beat_energy_debug.get("E", []))
        spread = np.array(beat_energy_debug.get("spread", []))

        if len(beat_times_energy) > 0 and len(beat_energy) > 0:
            min_len = min(len(beat_times_energy), len(beat_energy))
            ax3.plot(beat_times_energy[:min_len], beat_energy[:min_len], 'b-', alpha=0.6, linewidth=1, label='Beat Energy')
            if len(spread) > 0:
                min_len_spread = min(len(beat_times_energy), len(spread))
                ax3.plot(beat_times_energy[:min_len_spread], spread[:min_len_spread], 'purple', alpha=0.7, linewidth=1.5, label='Spread')

            if len(segments) > 0:
                for seg_time in segments:
                    ax3.axvline(x=seg_time, color='green', alpha=0.8, linewidth=2)

            ax3.set_ylabel('Energy / Spread')
            ax3.set_title('Beat Energy Analysis')
    elif bar_novelty and len(bar_novelty) > 1:
        bar_times, novelty_scores = bar_novelty
        if len(bar_times) > 0 and len(novelty_scores) > 0:
            min_len = min(len(bar_times), len(novelty_scores))
            ax3.plot(bar_times[:min_len], novelty_scores[:min_len], 'c-', alpha=0.8, linewidth=2,
                    label='Bar Novelty')

            if len(segments) > 0:
                for seg_time in segments:
                    ax3.axvline(x=seg_time, color='green', alpha=0.8, linewidth=2)

            ax3.set_ylabel('Novelty Score')
            ax3.set_title('Bar-Level Novelty')
    else:
        ax3.plot(rms_t, rms_db, 'b-', alpha=0.7, label='RMS Energy')
        ax3.set_ylabel('Energy (dB)')
        ax3.set_title('RMS Energy')

    ax3.set_xlabel('Time (seconds)')
    ax3.legend()
    ax3.grid(True, alpha=0.3)

    plt.tight_layout()
    return fig

def estimate_time_signature(beats: np.ndarray, tempo: float) -> str:
    if len(beats) < 4:
        return "4/4"
    
    beat_intervals = np.diff(beats)
    avg_interval = np.mean(beat_intervals)
    
    beats_per_measure = 4
    if avg_interval > 0:
        measure_duration = 60.0 / tempo * beats_per_measure
        if abs(avg_interval * beats_per_measure - measure_duration) < 0.1:
            return "4/4"
        elif abs(avg_interval * 3 - measure_duration) < 0.1:
            return "3/4"
        elif abs(avg_interval * 2 - measure_duration) < 0.1:
            return "2/4"
        elif abs(avg_interval * 6 - measure_duration) < 0.1:
            return "6/8"
    
    return "4/4"
