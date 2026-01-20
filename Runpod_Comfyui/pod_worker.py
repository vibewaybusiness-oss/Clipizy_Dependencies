import asyncio
import aiohttp
import torch
import time
import os
import sys
import importlib
import json
import subprocess
import traceback
import shutil
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from typing import Dict, Any, List, Optional

try:
    sys.stdout.reconfigure(line_buffering=True)
except (AttributeError, ValueError):
    pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
API_KEY = os.getenv("WORKFLOW_API_KEY", "local-test-key")
POD_ID = os.getenv("POD_ID", "local-pod-test")
MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", "1"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "2.0"))
POLL_INTERVAL_ACTIVE = float(os.getenv("POLL_INTERVAL_ACTIVE", "0.1"))
HEALTH_CHECK_INTERVAL = float(os.getenv("HEALTH_CHECK_INTERVAL", "15.0"))
QUEUE_POLL_TIMEOUT = float(os.getenv("QUEUE_POLL_TIMEOUT", "10.0"))
SETTINGS_FILE = os.getenv("SETTINGS_FILE", os.path.join(os.path.dirname(__file__), "settings.json"))
ENABLE_JOB_CLAIMING = os.getenv("ENABLE_JOB_CLAIMING", "false").lower() == "true"
QUEUE_NAMES_STR = os.getenv("QUEUE_NAMES", os.getenv("QUEUE_NAME", "")).strip()
QUEUE_NAMES = [q.strip() for q in QUEUE_NAMES_STR.split(",") if q.strip()] if QUEUE_NAMES_STR else []
DEBUG = os.getenv("DEBUG", "false").lower() == "true"

def get_headers(workflow_name: Optional[str] = None) -> Dict[str, str]:
    return {"Authorization": f"Bearer {API_KEY}"} if API_KEY else {}

HEADERS = get_headers()

_settings = {}
_status_tracking = {"last_log": 0.0}
_health_check_backoff_seconds = 0.0
_health_check_consecutive_429 = 0


def get_last_status_log():
    return _status_tracking["last_log"]


def set_last_status_log(value):
    _status_tracking["last_log"] = value


def debug_log(message: str, force: bool = False):
    if DEBUG or force:
        print(message)


def clean_string_values(obj):
    if isinstance(obj, str):
        cleaned = obj.strip()
        if cleaned.startswith('{') or cleaned.startswith('['):
            try:
                parsed = json.loads(cleaned)
                return clean_string_values(parsed)
            except (json.JSONDecodeError, ValueError):
                pass
        return cleaned
    elif isinstance(obj, dict):
        return {key: clean_string_values(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [clean_string_values(item) for item in obj]
    else:
        return obj


def get_total_vram_gb():
    if not torch.cuda.is_available():
        return 0.0
    torch.cuda.synchronize()
    stats = torch.cuda.mem_get_info()
    return stats[1] / 1e9


def get_free_vram_gb():
    if not torch.cuda.is_available():
        return 0.0
    torch.cuda.synchronize()
    stats = torch.cuda.mem_get_info()
    return stats[0] / 1e9


def get_used_vram_gb():
    total = get_total_vram_gb()
    free = get_free_vram_gb()
    return total - free


def get_gpu_id():
    if torch.cuda.is_available():
        return torch.cuda.current_device()
    return 0


def load_settings():
    global _settings
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                _settings = json.load(f)
            debug_log(f"[{POD_ID}] 📋 Loaded settings from {SETTINGS_FILE}")
            return True
        except Exception as e:
            debug_log(f"[{POD_ID}] ⚠️ Failed to load settings: {e}", force=True)
            _settings = {}
            return False
    _settings = {}
    return False


def save_settings():
    global _settings
    try:
        os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
        with open(SETTINGS_FILE, "w") as f:
            json.dump(_settings, f, indent=2)
        debug_log(f"[{POD_ID}] 💾 Saved settings to {SETTINGS_FILE}")
    except Exception as e:
        debug_log(f"[{POD_ID}] ⚠️ Failed to save settings: {e}", force=True)


def get_model_vram_usage(job_name: str, gpu_id: int) -> Optional[float]:
    gpu_key = f"gpu_{gpu_id}"
    if gpu_key not in _settings:
        return None
    model_key = f"model_{job_name}"
    if model_key not in _settings[gpu_key]:
        return None
    return _settings[gpu_key][model_key].get("vram_per_instance_gb")


def set_model_vram_usage(job_name: str, gpu_id: int, vram_gb: float):
    gpu_key = f"gpu_{gpu_id}"
    if gpu_key not in _settings:
        _settings[gpu_key] = {}
    model_key = f"model_{job_name}"
    if model_key not in _settings[gpu_key]:
        _settings[gpu_key][model_key] = {}
    _settings[gpu_key][model_key]["vram_per_instance_gb"] = vram_gb
    save_settings()


async def warmup_calibration(job_name: str) -> float:
    debug_log(f"[{POD_ID}] 🔥 Starting warmup calibration for {job_name}...")
    gpu_id = get_gpu_id()
    
    worker_module = None
    try:
        module = importlib.import_module(f"services.{job_name}")
        worker_module = module
    except ImportError:
        try:
            module = importlib.import_module(job_name)
            worker_module = module
        except ImportError:
            pass
    
    if worker_module and hasattr(worker_module, "setup_worker_for_calibration"):
        await worker_module.setup_worker_for_calibration()
    
    initial_vram = get_used_vram_gb()
    debug_log(f"[{POD_ID}] 📊 Initial VRAM usage: {initial_vram:.2f} GB")
    
    try:
        run_inference = get_worker_for_job(job_name)
        
        test_job = {
            "id": "warmup-calibration",
            "name": job_name,
            "inputs": {"prompt": "test"},
        }
        
        if worker_module and hasattr(worker_module, "prepare_job_for_calibration"):
            test_job = worker_module.prepare_job_for_calibration(test_job)
        
        loop = asyncio.get_event_loop()
        executor = ThreadPoolExecutor(max_workers=1)
        await loop.run_in_executor(executor, run_inference, test_job)
        executor.shutdown(wait=True)
        
        await asyncio.sleep(2)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        
        final_vram = get_used_vram_gb()
        vram_per_instance = max(0.1, final_vram - initial_vram)
        
        debug_log(f"[{POD_ID}] 📊 Final VRAM usage: {final_vram:.2f} GB")
        debug_log(f"[{POD_ID}] ✅ Calculated VRAM per instance: {vram_per_instance:.2f} GB")
        
        set_model_vram_usage(job_name, gpu_id, vram_per_instance)
        return vram_per_instance
        
    except Exception as e:
        print(f"[{POD_ID}] ❌ Warmup calibration failed: {e}", flush=True)
        if DEBUG:
            traceback.print_exc()
        raise


def calculate_instance_count(job_name: str, vram_per_instance: float) -> int:
    gpu_id = get_gpu_id()
    total_vram = get_total_vram_gb()
    free_vram = get_free_vram_gb()
    
    comfyui_vram_limit = os.getenv("COMFYUI_VRAM_GB")
    if comfyui_vram_limit and comfyui_vram_limit != "elastic":
        try:
            vram_limit_float = float(comfyui_vram_limit)
            available_vram = vram_limit_float
            print(f"[{POD_ID}] 📊 Using strict VRAM limit: {vram_limit_float:.2f}GB for ComfyUI (strict enforcement)")
        except (ValueError, TypeError):
            available_vram = free_vram - 2.0
    else:
        available_vram = free_vram - 2.0
    
    if available_vram < vram_per_instance:
        return 0
    
    max_instances = int(available_vram / vram_per_instance)
    max_instances = min(max_instances, MAX_CONCURRENCY)
    
    debug_log(f"[{POD_ID}] 📊 GPU {gpu_id}: Total={total_vram:.2f}GB, Free={free_vram:.2f}GB, Available={available_vram:.2f}GB")
    debug_log(f"[{POD_ID}] 📊 VRAM per instance: {vram_per_instance:.2f}GB -> Max instances: {max_instances}")
    
    return max(1, max_instances)


def get_worker_for_job(job_name: str):
    mapped_name = get_worker_module_for_queue(job_name)
    if mapped_name != job_name:
        job_name = mapped_name
    
    services_dir = os.path.join(SCRIPT_DIR, "services")
    module_file = os.path.join(services_dir, f"{job_name}.py")
    
    module_paths = []
    if os.path.exists(module_file):
        module_paths.append(f"services.{job_name}")
        module_paths.append(job_name)
    else:
        module_paths = [
            f"services.{job_name}",
            job_name,
            f"{job_name}.{job_name}",
        ]
    
    for module_path in module_paths:
        try:
            module = importlib.import_module(module_path)
            if hasattr(module, "run_inference"):
                debug_log(f"[{POD_ID}] ✅ Loaded worker module: {module_path}")
                return module.run_inference
        except ImportError as e:
            error_msg = str(e)
            if "No module named 'services'" not in error_msg and "No module named" not in error_msg:
                print(f"[{POD_ID}] ⚠️ ImportError for {module_path}: {e}")
            continue
        except Exception as e:
            print(f"[{POD_ID}] ⚠️ Error loading {module_path}: {e}")
            continue
    
    available_files = [f for f in os.listdir(SCRIPT_DIR) if f.endswith('.py') and not f.startswith('__')]
    services_files = []
    if os.path.isdir(services_dir):
        services_files = [f for f in os.listdir(services_dir) if f.endswith('.py') and not f.startswith('__')]
    raise ImportError(
        f"Could not load workflow module for '{job_name}'. Tried: {', '.join(module_paths)}\n"
        f"Script directory: {SCRIPT_DIR}\n"
        f"Available Python files: {', '.join(available_files)}\n"
        f"Services directory: {services_dir}\n"
        f"Available service files: {', '.join(services_files) if services_files else 'none'}"
    )


async def claim_job(session, job_id: str, workflow_name: Optional[str] = None) -> bool:
    if not ENABLE_JOB_CLAIMING:
        return True
    
    try:
        headers = get_headers(workflow_name)
        timeout = aiohttp.ClientTimeout(total=30, connect=5)
        async with session.post(
            f"{BACKEND_URL}/api/ai/runpod/jobs/{job_id}/claim",
            json={"pod": POD_ID},
            headers=headers,
            timeout=timeout,
        ) as resp:
            if resp.status == 200:
                return True
            elif resp.status == 409:
                debug_log(f"[{POD_ID}] ⚠️ Job {job_id} already claimed by another pod")
                return False
            elif resp.status == 404:
                debug_log(f"[{POD_ID}] ⚠️ Claim endpoint not found, assuming backend doesn't support claiming")
                return True
            else:
                debug_log(f"[{POD_ID}] ⚠️ Failed to claim job {job_id}: {resp.status}")
                return False
    except aiohttp.ClientError as e:
        debug_log(f"[{POD_ID}] ⚠️ Error claiming job {job_id}: {e} (assuming backend doesn't support claiming)")
        return True
    except Exception as e:
        debug_log(f"[{POD_ID}] ⚠️ Unexpected error claiming job {job_id}: {e}")
        return False


async def send_health_check(session, force_log: bool = False):
    global _health_check_backoff_seconds, _health_check_consecutive_429
    try:
        gpu_id = get_gpu_id()
        total_vram = get_total_vram_gb()
        free_vram = get_free_vram_gb()
        used_vram = get_used_vram_gb()
        
        health_data = {
            "pod": POD_ID,
            "status": "healthy",
            "gpu_id": gpu_id,
            "vram": {
                "total_gb": round(total_vram, 2),
                "free_gb": round(free_vram, 2),
                "used_gb": round(used_vram, 2),
            },
            "instances": {},
            "timestamp": time.time(),
        }
        
        current_time = time.time()
        last_log_time = get_last_status_log()
        should_log = DEBUG or force_log or (current_time - last_log_time) >= 30.0
        
        if should_log:
            debug_log(f"[{POD_ID}] 📡 Sending health check to {BACKEND_URL}/api/ai/runpod/pods/{POD_ID}/health", force=should_log)
        
        headers = get_headers()
        timeout = aiohttp.ClientTimeout(total=30, connect=5)
        async with session.post(
            f"{BACKEND_URL}/api/ai/runpod/pods/{POD_ID}/health",
            json=health_data,
            headers=headers,
            timeout=timeout,
        ) as resp:
            if resp.status == 200:
                if should_log:
                    print(f"[{POD_ID}] ✅ Health check successful", flush=True)
                    set_last_status_log(current_time)
                _health_check_consecutive_429 = 0
                _health_check_backoff_seconds = 0.0
                return True
            elif resp.status == 429:
                _health_check_consecutive_429 += 1
                backoff = min(HEALTH_CHECK_INTERVAL * (2 ** min(_health_check_consecutive_429, 5)), 300.0)
                _health_check_backoff_seconds = backoff
                debug_log(f"[{POD_ID}] ⚠️ Health check rate limited (429) - backing off for {backoff:.1f}s (consecutive: {_health_check_consecutive_429})", force=True)
                return False
            elif resp.status == 404:
                debug_log(f"[{POD_ID}] ⚠️ Health check endpoint not found (404)", force=should_log)
                return False
            else:
                debug_log(f"[{POD_ID}] ⚠️ Health check failed: {resp.status}", force=should_log)
                return False
    except aiohttp.ClientError as e:
        debug_log(f"[{POD_ID}] ⚠️ Health check error: {e}", force=True)
        if DEBUG:
            traceback.print_exc()
        return False
    except Exception as e:
        debug_log(f"[{POD_ID}] ⚠️ Unexpected health check error: {e}", force=True)
        if DEBUG:
            traceback.print_exc()
        return False


async def health_check_loop(session):
    global _health_check_backoff_seconds
    while True:
        try:
            await send_health_check(session)
            sleep_time = _health_check_backoff_seconds if _health_check_backoff_seconds > 0 else HEALTH_CHECK_INTERVAL
            await asyncio.sleep(sleep_time)
        except Exception as e:
            debug_log(f"[{POD_ID}] Health check loop error: {e}", force=True)
            sleep_time = _health_check_backoff_seconds if _health_check_backoff_seconds > 0 else HEALTH_CHECK_INTERVAL
            await asyncio.sleep(sleep_time)


async def fetch_queue_jobs(session, queue_name, headers, timeout):
    try:
        url = f"{BACKEND_URL}/api/ai/runpod/queue/next"
        params = {"queue": queue_name, "limit": MAX_CONCURRENCY * 2, "pod": POD_ID}
        debug_log(f"[{POD_ID}] 📥 Fetching jobs from queue '{queue_name}'")
        async with session.get(
            url,
            params=params,
            headers=headers,
            timeout=timeout,
        ) as resp:
            if resp.status == 200:
                queue_jobs = await resp.json()
                return queue_name, queue_jobs if queue_jobs else []
            else:
                response_text = await resp.text()
                debug_log(f"[{POD_ID}] ⚠️ Queue fetch failed for '{queue_name}': status={resp.status}, response={response_text[:200]}")
                return queue_name, []
    except Exception as e:
        debug_log(f"[{POD_ID}] ⚠️ Failed to fetch jobs from queue {queue_name}: {e}", force=True)
        if DEBUG:
            traceback.print_exc()
        return queue_name, []


async def handle_job(session, job, executor, instance_id: Optional[int] = None):
    loop = asyncio.get_event_loop()
    job_id = job.get("id", "unknown")
    job_name = job.get("name")
    priority_level = job.get("priority_level", 0)
    
    if not job_name:
        print(f"[{POD_ID}] ❌ Job {job_id} missing 'name' field.")
        return

    priority_tier = ["free", "creator", "pro", "business"][min(priority_level, 3)]
    debug_log(f"[{POD_ID}] 📋 Processing job {job_id} (priority: {priority_tier}, level: {priority_level})")
    
    inputs = job.get("inputs", {})
    if isinstance(inputs, dict):
        prompt = inputs.get("prompt") or job.get("prompt", "")
        if prompt:
            print(f"[{POD_ID}] 📥 Received input prompt ({len(prompt)} chars): {prompt}", flush=True)

    claimed = await claim_job(session, job_id, job_name)
    if not claimed:
        debug_log(f"[{POD_ID}] ⏭️ Skipping job {job_id} (not claimed)")
        return

    try:
        mapped_name = get_worker_module_for_queue(job_name)
        if mapped_name != job_name:
            job_name = mapped_name
            job["name"] = job_name
        
        run_inference = get_worker_for_job(job_name)
        
        worker_module = None
        try:
            module = importlib.import_module(f"services.{job_name}")
            worker_module = module
        except ImportError:
            try:
                module = importlib.import_module(job_name)
                worker_module = module
            except ImportError:
                pass
        
        if worker_module and hasattr(worker_module, "prepare_job"):
            job = worker_module.prepare_job(job, instance_id)
        
        result = await loop.run_in_executor(executor, run_inference, job)

        output_text = result.get("output", "")
        if isinstance(output_text, (str, dict, list)):
            output_text = clean_string_values(output_text)
            result["output"] = output_text
        if isinstance(output_text, dict):
            output_json = json.dumps(output_text, indent=2)
            print(f"[{POD_ID}] 📤 Sending result (dict, {len(output_json)} chars): {output_json}", flush=True)
        elif output_text:
            print(f"[{POD_ID}] 📤 Sending result ({len(output_text)} chars): {output_text}", flush=True)
        
        headers = get_headers(job_name)
        timeout = aiohttp.ClientTimeout(total=300, connect=10)
        await session.post(
            f"{BACKEND_URL}/api/ai/runpod/jobs/{job_id}/complete",
            json=result,
            headers=headers,
            timeout=timeout,
        )
        print(f"[{POD_ID}] ✅ Job {job_id} completed.", flush=True)
        
        job_dir = result.get("job_dir")
        if not job_dir:
            job_dir = os.path.join(ROOT_DIR, "jobs", job_id)
        
        if job_dir and os.path.exists(job_dir):
            try:
                shutil.rmtree(job_dir, ignore_errors=True)
                debug_log(f"[{POD_ID}] 🗑️ Cleaned up job directory: {job_dir}")
            except Exception as cleanup_err:
                debug_log(f"[{POD_ID}] ⚠️ Failed to cleanup job directory {job_dir}: {cleanup_err}", force=True)
    except Exception as e:
        print(f"[{POD_ID}] ❌ Job {job_id} failed: {type(e).__name__}: {str(e)}", flush=True)
        if DEBUG:
            traceback.print_exc()
        try:
            headers = get_headers(job_name)
            timeout = aiohttp.ClientTimeout(total=60, connect=10)
            await session.post(
                f"{BACKEND_URL}/api/ai/runpod/jobs/{job_id}/fail",
                json={"error": str(e)},
                headers=headers,
                timeout=timeout,
            )
        except Exception as fail_err:
            debug_log(f"[{POD_ID}] ⚠️ Failed to report job {job_id} failure: {type(fail_err).__name__}: {str(fail_err)}", force=True)


def get_worker_module_for_queue(queue_name: str) -> str:
    queue_to_module = {
        "image_generator": "image_generator",
        "image_generation": "image_generator",
        "video_generator": "pod_worker_video_generator",
        "video_generation": "pod_worker_video_generator",
        "image": "image_generator",
        "video": "pod_worker_video_generator",
    }
    return queue_to_module.get(queue_name, queue_name)


async def worker_loop():
    load_settings()
    
    if not QUEUE_NAMES:
        print(f"[{POD_ID}] ❌ QUEUE_NAMES environment variable is required", flush=True)
        print(f"[{POD_ID}]    Set QUEUE_NAMES to comma-separated queue names (e.g., 'image_generator,video_generator')", flush=True)
        return
    
    queue_to_module = {}
    for queue_name in QUEUE_NAMES:
        module_name = get_worker_module_for_queue(queue_name)
        queue_to_module[queue_name] = module_name
    
    debug_log(f"[{POD_ID}] 📋 Queue Configuration:")
    for queue_name, module_name in queue_to_module.items():
        debug_log(f"[{POD_ID}]    Queue: {queue_name} -> Module: {module_name}")
    
    debug_log(f"[{POD_ID}] 🔍 Verifying worker modules...")
    for queue_name, module_name in queue_to_module.items():
        try:
            worker_func = get_worker_for_job(module_name)
            debug_log(f"[{POD_ID}] ✅ {module_name} ready (function: {worker_func.__name__})")
        except ImportError as e:
            debug_log(f"[{POD_ID}] ⚠️  {module_name} not available: {e}")
            debug_log(f"[{POD_ID}]    Continuing anyway, will attempt to load at runtime...")
    
    gpu_id = get_gpu_id()
    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(gpu_id)
        total_vram = get_total_vram_gb()
        debug_log(f"[{POD_ID}] 🎮 Using GPU {gpu_id}: {gpu_name} ({total_vram:.2f} GB VRAM)")
    else:
        debug_log(f"[{POD_ID}] ⚠️  Running without GPU acceleration")
    
    backend_port = BACKEND_URL.split(":")[2].split("/")[0] if ":" in BACKEND_URL else "unknown"
    debug_log(f"[{POD_ID}] 🔗 Backend URL: {BACKEND_URL} (port {backend_port} reserved for Clipizy backend)")
    
    executor = ThreadPoolExecutor(max_workers=MAX_CONCURRENCY)
    async with aiohttp.ClientSession() as session:
        debug_log(f"[{POD_ID}] 🚀 Worker started with concurrency={MAX_CONCURRENCY}")
        
        health_check_task = asyncio.create_task(health_check_loop(session))
        
        await send_health_check(session)
        
        if get_last_status_log() == 0.0:
            set_last_status_log(time.time())
        
        while True:
            try:
                free_vram = get_free_vram_gb()
                
                jobs_by_queue = {}
                queue_names = QUEUE_NAMES
                
                current_time = time.time()
                last_log_time = get_last_status_log()
                if last_log_time == 0.0:
                    set_last_status_log(current_time)
                    last_log_time = current_time
                time_since_last = current_time - last_log_time
                should_log_status = DEBUG or time_since_last >= 30.0
                
                if should_log_status:
                    print(f"[{POD_ID}] 🔍 Polling queues: {queue_names}", flush=True)
                
                for queue_name in QUEUE_NAMES:
                    try:
                        url = f"{BACKEND_URL}/api/ai/runpod/queue/next"
                        params = {"queue": queue_name, "limit": MAX_CONCURRENCY * 2, "pod": POD_ID}
                        headers = get_headers(queue_name)
                        timeout = aiohttp.ClientTimeout(total=30, connect=5)
                        debug_log(f"[{POD_ID}] 📥 Fetching jobs from queue '{queue_name}' (URL: {url}, params: {params})")
                        async with session.get(
                            url,
                            params=params,
                            headers=headers,
                            timeout=timeout,
                        ) as resp:
                            if resp.status == 200:
                                queue_jobs = await resp.json()
                                job_count = len(queue_jobs) if queue_jobs else 0
                                if should_log_status or job_count > 0:
                                    print(f"[{POD_ID}] 📦 Received {job_count} jobs from queue '{queue_name}'", flush=True)
                                if queue_jobs:
                                    if should_log_status or DEBUG:
                                        print(f"[{POD_ID}] ✅ Jobs received: {[job.get('id', 'unknown') for job in queue_jobs]}")
                                    jobs_by_queue[queue_name] = queue_jobs
                                    if should_log_status:
                                        set_last_status_log(current_time)
                            else:
                                response_text = await resp.text()
                                debug_log(f"[{POD_ID}] ⚠️ Queue fetch failed for '{queue_name}': status={resp.status}, response={response_text[:200]}")
                    except Exception as e:
                        debug_log(f"[{POD_ID}] ⚠️ Failed to fetch jobs from queue {queue_name}: {e}", force=True)
                        if DEBUG:
                            traceback.print_exc()

                if not jobs_by_queue:
                    debug_log(f"[{POD_ID}] ⏳ No jobs available, waiting {POLL_INTERVAL}s...")
                    await asyncio.sleep(POLL_INTERVAL)
                    continue

                all_jobs = []
                for queue_name, queue_jobs in jobs_by_queue.items():
                    for job in queue_jobs:
                        job_name = job.get("name")
                        if not job_name:
                            job_name = get_worker_module_for_queue(queue_name)
                        elif job_name in ["image_generator", "video_generator", "image", "video", "image_generation", "video_generation"]:
                            job_name = get_worker_module_for_queue(job_name)
                        job["name"] = job_name
                        job_id = job.get("id", "unknown")
                        if should_log_status or DEBUG:
                            print(f"[{POD_ID}] 📋 Job queued: {job_id} (queue: {queue_name}, module: {job_name})", flush=True)
                        all_jobs.append(job)

                jobs_by_name = {}
                for job in all_jobs:
                    job_name = job.get("name")
                    if not job_name:
                        continue
                    if job_name not in jobs_by_name:
                        jobs_by_name[job_name] = []
                    jobs_by_name[job_name].append(job)

                tasks = []
                
                for job_name, job_list in jobs_by_name.items():
                    mapped_name = get_worker_module_for_queue(job_name)
                    if mapped_name != job_name:
                        job_name = mapped_name
                        for job in job_list:
                            job["name"] = job_name
                    
                    worker_module = None
                    try:
                        module = importlib.import_module(f"services.{job_name}")
                        worker_module = module
                    except ImportError:
                        try:
                            module = importlib.import_module(job_name)
                            worker_module = module
                        except ImportError:
                            pass
                    
                    vram_per_instance = get_model_vram_usage(job_name, gpu_id)
                    
                    if vram_per_instance is None:
                        debug_log(f"[{POD_ID}] 🔥 First run for {job_name}, starting calibration...")
                        vram_per_instance = await warmup_calibration(job_name)
                    
                    num_instances = calculate_instance_count(job_name, vram_per_instance)
                    
                    if worker_module and hasattr(worker_module, "setup_worker_instances"):
                        await worker_module.setup_worker_instances(num_instances)
                    
                    capacity = min(len(job_list), num_instances if num_instances > 0 else MAX_CONCURRENCY)
                    for i, job in enumerate(job_list[:capacity]):
                        instance_id = None
                        if worker_module and hasattr(worker_module, "get_instance_for_job"):
                            instance_id = worker_module.get_instance_for_job(i)
                        tasks.append(handle_job(session, job, executor, instance_id))

                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)

            except Exception as e:
                debug_log(f"[{POD_ID}] Worker loop error: {e}", force=True)
                await asyncio.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    print(f"[{POD_ID}] 🔍 Checking GPU availability...")
    if torch.cuda.is_available():
        print(f"[{POD_ID}] ✅ CUDA available: {torch.version.cuda}")
        print(f"[{POD_ID}] ✅ GPU count: {torch.cuda.device_count()}")
        for i in range(torch.cuda.device_count()):
            print(f"[{POD_ID}] ✅ GPU {i}: {torch.cuda.get_device_name(i)}")
            total_mem = torch.cuda.get_device_properties(i).total_memory / 1e9
            print(f"[{POD_ID}] ✅ GPU {i} Total Memory: {total_mem:.2f} GB")
        torch.cuda.init()
    else:
        print(f"[{POD_ID}] ⚠️  CUDA not available - running on CPU")
        print(f"[{POD_ID}] ⚠️  GPU features will be limited")
    try:
        asyncio.run(worker_loop())
    finally:
        cleanup_modules = []
        for filename in os.listdir(SCRIPT_DIR):
            if filename.endswith('.py') and not filename.startswith('__'):
                module_name = filename[:-3]
                if module_name not in ['pod_worker', 's3_file_upload']:
                    cleanup_modules.append(module_name)
        
        if not cleanup_modules and QUEUE_NAMES:
            cleanup_modules = [get_worker_module_for_queue(q) for q in QUEUE_NAMES]
        
        for module_name in cleanup_modules:
            try:
                module = importlib.import_module(f"services.{module_name}")
                if hasattr(module, "cleanup_instances"):
                    module.cleanup_instances()
            except ImportError:
                try:
                    module = importlib.import_module(module_name)
                    if hasattr(module, "cleanup_instances"):
                        module.cleanup_instances()
                except Exception:
                    pass
            except Exception:
                pass



