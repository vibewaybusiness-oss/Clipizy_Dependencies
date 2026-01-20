import os
import sys
import asyncio
import aiohttp
import logging
import time
from typing import Dict, Optional, Tuple

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

BACKEND_URL = os.getenv('BACKEND_URL', 'http://localhost:8000')
WORKFLOW_API_KEY = os.getenv('WORKFLOW_API_KEY', 'local-test-key')
POD_ID = os.getenv('POD_ID', 'local-pod-test')
MAX_CONCURRENCY = int(os.getenv('MAX_CONCURRENCY', '2'))
POLL_INTERVAL = float(os.getenv('POLL_INTERVAL', '0.1'))
OLLAMA_BASE_URL = os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434')
HEALTH_CHECK_INTERVAL = float(os.getenv('HEALTH_CHECK_INTERVAL', '60.0'))

_health_check_backoff_seconds = 0.0
_health_check_consecutive_429 = 0

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from services.text_generator import run_inference

async def wait_for_ollama_ready(max_retries: int = 60, retry_interval: int = 5) -> bool:
    logger.info(f"⏳ Waiting for Ollama service to be ready at {OLLAMA_BASE_URL}...")
    
    for attempt in range(1, max_retries + 1):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{OLLAMA_BASE_URL}/") as response:
                    if response.status == 200:
                        text = await response.text()
                        if "Ollama is running" in text or response.status == 200:
                            logger.info("✅ Ollama service is ready!")
                            return True
        except Exception as e:
            if attempt % 10 == 0:
                logger.info(f"⏳ Still waiting for Ollama... (attempt {attempt}/{max_retries})")
            else:
                logger.debug(f"⏳ Ollama not ready yet, waiting... (attempt {attempt}/{max_retries})")
        
        await asyncio.sleep(retry_interval)
    
    logger.error(f"❌ Ollama service did not become ready after {max_retries} attempts")
    return False

async def fetch_job(session: aiohttp.ClientSession) -> Tuple[Optional[Dict], Optional[int]]:
    url = f"{BACKEND_URL}/queue/next"
    headers = {
        'Authorization': f'Bearer {WORKFLOW_API_KEY}',
        'Content-Type': 'application/json'
    }
    params = {
        'pod_id': POD_ID,
        'queue_name': 'text_generator'
    }
    
    try:
        async with session.get(url, headers=headers, params=params) as response:
            if response.status == 200:
                response_data = await response.json()
                queue_size = None
                job = None
                
                response_type = type(response_data).__name__
                
                if isinstance(response_data, dict):
                    if 'queue_size' in response_data:
                        queue_size = response_data['queue_size']
                    if 'id' in response_data:
                        job = response_data
                elif isinstance(response_data, list):
                    queue_size = len(response_data)
                    if len(response_data) > 0:
                        first_item = response_data[0]
                        if isinstance(first_item, dict) and 'id' in first_item:
                            job = first_item
                        else:
                            logger.debug(f"First item in list is not a valid job dict. Type: {type(first_item).__name__}")
                else:
                    logger.warning(f"Unexpected response type: {response_type}, value: {str(response_data)[:200]}")
                    return None, None
                
                if isinstance(job, dict) and 'id' in job:
                    job_id = job['id']
                    logger.info(f"📥 Job fetched: {job_id} | Queue size: {queue_size if queue_size is not None else 'unknown'}")
                    return job, queue_size
                
                return None, queue_size
            elif response.status == 404:
                return None, None
            else:
                logger.warning(f"Unexpected status code: {response.status}")
                return None, None
    except AttributeError as e:
        logger.error(f"AttributeError fetching job: {e} | Response type may be incorrect. Check logs above for response structure.", exc_info=True)
        return None, None
    except Exception as e:
        logger.error(f"Error fetching job: {e}", exc_info=True)
        return None, None

async def report_job_status(session: aiohttp.ClientSession, job_id: str, status: str, output: Optional[Dict] = None, error: Optional[str] = None):
    url = f"{BACKEND_URL}/queue/{job_id}/complete"
    headers = {
        'Authorization': f'Bearer {WORKFLOW_API_KEY}',
        'Content-Type': 'application/json'
    }
    
    payload = {
        'status': status,
        'pod_id': POD_ID
    }
    
    if output:
        payload['output'] = output
    if error:
        payload['error'] = error
    
    try:
        async with session.post(url, headers=headers, json=payload) as response:
            if response.status == 200:
                logger.info(f"✅ Job {job_id} status reported: {status}")
            else:
                logger.warning(f"Failed to report job status: {response.status}")
    except Exception as e:
        logger.error(f"Error reporting job status: {e}")

async def send_health_check(session: aiohttp.ClientSession) -> bool:
    global _health_check_backoff_seconds, _health_check_consecutive_429
    try:
        health_data = {
            "pod": POD_ID,
            "status": "healthy",
            "timestamp": time.time(),
        }
        
        headers = {
            'Authorization': f'Bearer {WORKFLOW_API_KEY}',
            'Content-Type': 'application/json'
        }
        
        timeout = aiohttp.ClientTimeout(total=30, connect=5)
        async with session.post(
            f"{BACKEND_URL}/api/ai/runpod/pods/{POD_ID}/health",
            json=health_data,
            headers=headers,
            timeout=timeout,
        ) as resp:
            if resp.status == 200:
                logger.info(f"💚 Health check successful | Pod: {POD_ID} | Status: healthy")
                _health_check_consecutive_429 = 0
                _health_check_backoff_seconds = 0.0
                return True
            elif resp.status == 429:
                _health_check_consecutive_429 += 1
                backoff = min(HEALTH_CHECK_INTERVAL * (2 ** min(_health_check_consecutive_429, 5)), 300.0)
                _health_check_backoff_seconds = backoff
                logger.warning(f"⚠️ Health check rate limited (429) - backing off for {backoff:.1f}s (consecutive: {_health_check_consecutive_429})")
                return False
            elif resp.status == 404:
                logger.warning(f"⚠️ Health check endpoint not found (404)")
                return False
            else:
                logger.warning(f"⚠️ Health check failed: {resp.status}")
                return False
    except aiohttp.ClientError as e:
        logger.error(f"⚠️ Health check error: {e}")
        return False
    except Exception as e:
        logger.error(f"⚠️ Unexpected health check error: {e}")
        return False

async def health_check_loop(session: aiohttp.ClientSession):
    global _health_check_backoff_seconds
    while True:
        try:
            await send_health_check(session)
            sleep_time = _health_check_backoff_seconds if _health_check_backoff_seconds > 0 else HEALTH_CHECK_INTERVAL
            await asyncio.sleep(sleep_time)
        except Exception as e:
            logger.error(f"Health check loop error: {e}")
            sleep_time = _health_check_backoff_seconds if _health_check_backoff_seconds > 0 else HEALTH_CHECK_INTERVAL
            await asyncio.sleep(sleep_time)

async def process_job(job: Dict, session: aiohttp.ClientSession):
    job_id = job.get('id')
    logger.info(f"Processing job {job_id}")
    
    work_dir = os.path.join('/tmp/jobs', job_id)
    cache_dir = os.path.join(work_dir, 'cache')
    
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)
    
    try:
        result = await run_inference(job, work_dir, cache_dir)
        
        if result.get('status') == 'success':
            await report_job_status(session, job_id, 'completed', output=result.get('output'))
        else:
            await report_job_status(session, job_id, 'failed', error=result.get('error', 'Unknown error'))
    except Exception as e:
        logger.error(f"Error processing job {job_id}: {e}", exc_info=True)
        await report_job_status(session, job_id, 'failed', error=str(e))
    finally:
        import shutil
        if os.path.exists(work_dir):
            try:
                shutil.rmtree(work_dir)
            except Exception:
                pass

async def worker_loop():
    if not await wait_for_ollama_ready():
        logger.error("Failed to connect to Ollama service. Exiting.")
        return
    
    logger.info(f"🔍 Verifying worker modules...")
    try:
        from services import text_generator
        if hasattr(text_generator, 'run_inference'):
            logger.info(f"✅ text_generator ready (function: {text_generator.run_inference})")
        else:
            logger.warning("⚠️  text_generator.run_inference not found")
    except Exception as e:
        logger.warning(f"⚠️  Error verifying text_generator: {e}")
    
    logger.info(f"🚀 Worker started with concurrency={MAX_CONCURRENCY} | Poll interval: {POLL_INTERVAL}s | Health check interval: {HEALTH_CHECK_INTERVAL}s")
    
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)
    
    async with aiohttp.ClientSession() as session:
        health_task = asyncio.create_task(health_check_loop(session))
        
        try:
            while True:
                try:
                    job, queue_size = await fetch_job(session)
                    
                    if job:
                        async with semaphore:
                            await process_job(job, session)
                    else:
                        await asyncio.sleep(POLL_INTERVAL)
                except KeyboardInterrupt:
                    logger.info("Received interrupt signal, shutting down...")
                    break
                except Exception as e:
                    logger.error(f"Error in worker loop: {e}", exc_info=True)
                    await asyncio.sleep(POLL_INTERVAL)
        finally:
            health_task.cancel()
            try:
                await health_task
            except asyncio.CancelledError:
                pass

def main():
    try:
        asyncio.run(worker_loop())
    except KeyboardInterrupt:
        logger.info("Worker stopped")

if __name__ == '__main__':
    main()

