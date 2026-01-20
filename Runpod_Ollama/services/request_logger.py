import os
import json
import time
from datetime import datetime
from typing import Dict, Any, Optional
from collections import deque
import threading

MAX_REQUESTS = 50
LOGS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'logs')
LOG_FILE = os.path.join(LOGS_DIR, 'ollama_requests.json')

_lock = threading.Lock()
_requests = deque(maxlen=MAX_REQUESTS)

def _ensure_logs_dir():
    os.makedirs(LOGS_DIR, exist_ok=True)

def _load_existing_logs():
    global _requests
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, list):
                    _requests = deque(data[-MAX_REQUESTS:], maxlen=MAX_REQUESTS)
        except Exception:
            _requests = deque(maxlen=MAX_REQUESTS)
    else:
        _requests = deque(maxlen=MAX_REQUESTS)

def _save_logs():
    try:
        with open(LOG_FILE, 'w', encoding='utf-8') as f:
            json.dump(list(_requests), f, indent=2, ensure_ascii=False)
    except Exception:
        pass

def log_request(
    url: str,
    method: str,
    payload: Optional[Dict[str, Any]] = None,
    response_status: Optional[int] = None,
    response_data: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
    duration_ms: Optional[float] = None
):
    _ensure_logs_dir()
    
    with _lock:
        if not _requests:
            _load_existing_logs()
        
        log_entry = {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'url': url,
            'method': method,
            'payload': payload,
            'response_status': response_status,
            'response_data': response_data,
            'error': error,
            'duration_ms': duration_ms
        }
        
        _requests.append(log_entry)
        _save_logs()

def get_logs() -> list:
    with _lock:
        if not _requests:
            _load_existing_logs()
        return list(_requests)

def clear_logs():
    global _requests
    with _lock:
        _requests.clear()
        if os.path.exists(LOG_FILE):
            try:
                os.remove(LOG_FILE)
            except Exception:
                pass

