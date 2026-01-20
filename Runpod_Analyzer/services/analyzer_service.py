import os
import torch
from typing import List, Dict, Optional

try:
    import whisper
except ImportError:
    whisper = None

_whisper_model_cache = {}

def load_whisper_model(model_name: str = None, device: str = None):
    if whisper is None:
        raise ImportError("whisper module not found. Install it with: pip install openai-whisper")
    
    if model_name is None:
        model_name = os.getenv('WHISPER_MODEL', 'small')
    
    if model_name.startswith('openai/whisper-'):
        model_name = model_name.replace('openai/whisper-', '')
    elif model_name.startswith('openai/'):
        model_name = model_name.replace('openai/', '')
    
    if device is None:
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
    
    cache_key = f"{model_name}_{device}"
    if cache_key in _whisper_model_cache:
        return _whisper_model_cache[cache_key]
    
    if not hasattr(whisper, 'load_model'):
        whisper_attrs = [attr for attr in dir(whisper) if not attr.startswith('_')][:10]
        whisper_file = getattr(whisper, '__file__', 'unknown')
        raise AttributeError(
            f"whisper module does not have 'load_model' function.\n"
            f"  Whisper module location: {whisper_file}\n"
            f"  Available attributes: {whisper_attrs}\n"
            f"  This usually means the wrong whisper package is installed.\n"
            f"  Solution: pip uninstall whisper && pip install openai-whisper"
        )
    
    try:
        import inspect
        sig = inspect.signature(whisper.load_model)
        if 'device' in sig.parameters:
            model = whisper.load_model(model_name, device=device)
        else:
            model = whisper.load_model(model_name)
            if hasattr(model, 'to') and device != 'cpu':
                model = model.to(device)
    except TypeError as e:
        try:
            model = whisper.load_model(model_name)
            if hasattr(model, 'to') and device != 'cpu':
                model = model.to(device)
        except Exception as e2:
            raise RuntimeError(f"Failed to load whisper model '{model_name}': {e2}")
    except Exception as e:
        raise RuntimeError(f"Failed to load whisper model '{model_name}': {e}")
    
    _whisper_model_cache[cache_key] = model
    return model

def transcribe_audio(audio_path: str, model_name: str = None, language: str = None) -> Dict:
    model = load_whisper_model(model_name)
    
    result = model.transcribe(
        audio_path,
        language=language,
        word_timestamps=True,
        verbose=False
    )
    
    return result

def extract_lyrics_with_timestamps(transcription_result: Dict) -> List[Dict]:
    lyrics = []
    
    if 'segments' in transcription_result:
        for segment in transcription_result['segments']:
            if 'words' in segment:
                for word in segment['words']:
                    lyrics.append({
                        'start_sec': word.get('start', segment.get('start', 0)),
                        'end_sec': word.get('end', segment.get('end', 0)),
                        'text': word.get('word', '').strip()
                    })
            else:
                lyrics.append({
                    'start_sec': segment.get('start', 0),
                    'end_sec': segment.get('end', 0),
                    'text': segment.get('text', '').strip()
                })
    
    return lyrics

def filter_noise_segments(lyrics: List[Dict], min_length: float = 0.5) -> List[Dict]:
    filtered = []
    for lyric in lyrics:
        duration = lyric.get('end_sec', 0) - lyric.get('start_sec', 0)
        text = lyric.get('text', '').strip()
        
        if duration >= min_length and len(text) > 0:
            filtered.append(lyric)
    
    return filtered

