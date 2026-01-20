import os
import sys
import asyncio
import aiohttp
import logging
import torch

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

BACKEND_URL = os.getenv('BACKEND_URL', 'http://localhost:8000')
WORKFLOW_API_KEY = os.getenv('WORKFLOW_API_KEY', 'local-test-key')
POD_ID = os.getenv('POD_ID', 'local-pod-test')
MAX_CONCURRENCY = int(os.getenv('MAX_CONCURRENCY', '4'))
POLL_INTERVAL = float(os.getenv('POLL_INTERVAL', '2.0'))
WORK_ROOT = os.getenv('WORK_ROOT', '/tmp/jobs')

sys.path.insert(0, os.path.dirname(__file__))
from videomaker.videomaker import run_inference

def get_free_vram_gb() -> float:
    if torch.cuda.is_available():
        return torch.cuda.get_device_properties(0).total_memory / (1024**3) - torch.cuda.memory_allocated(0) / (1024**3)
    return 0.0

async def fetch_jobs(session: aiohttp.ClientSession, count: int) -> list:
    url = f"{BACKEND_URL}/queue/next"
    headers = {
        'Authorization': f'Bearer {WORKFLOW_API_KEY}',
        'Content-Type': 'application/json'
    }
    params = {
        'pod_id': POD_ID,
        'queue_name': 'videomaker',
        'count': count
    }
    
    try:
        async with session.get(url, headers=headers, params=params) as response:
            if response.status == 200:
                jobs = await response.json()
                if isinstance(jobs, list):
                    return jobs
                elif isinstance(jobs, dict) and jobs.get('id'):
                    return [jobs]
                return []
            elif response.status == 404:
                return []
            else:
                logger.warning(f"Unexpected status code: {response.status}")
                return []
    except Exception as e:
        logger.error(f"Error fetching jobs: {e}")
        return []

async def report_job_status(session: aiohttp.ClientSession, job_id: str, status: str, output: dict = None, error: str = None):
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
                logger.info(f"Job {job_id} status reported: {status}")
            else:
                logger.warning(f"Failed to report job status: {response.status}")
    except Exception as e:
        logger.error(f"Error reporting job status: {e}")

async def process_job(job: dict, session: aiohttp.ClientSession):
    job_id = job.get('id')
    logger.info(f"Processing job {job_id}")
    
    inputs = job.get('input', {})
    uid = inputs.get('uid', job_id)
    
    work_dir = os.path.join(WORK_ROOT, uid)
    cache_dir = os.path.join(work_dir, 's3cache')
    
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)
    
    try:
        result = run_inference(job, work_dir, cache_dir)
        
        if result.get('status') == 'success':
            await report_job_status(session, job_id, 'completed', output=result)
            
            import shutil
            if os.path.exists(work_dir):
                shutil.rmtree(work_dir)
        else:
            await report_job_status(session, job_id, 'failed', error=result.get('error', 'Unknown error'))
    except Exception as e:
        logger.error(f"Error processing job {job_id}: {e}", exc_info=True)
        await report_job_status(session, job_id, 'failed', error=str(e))

async def worker_loop():
    logger.info(f"Starting orchestrator (POD_ID={POD_ID}, MAX_CONCURRENCY={MAX_CONCURRENCY})")
    
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)
    
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                free_vram = get_free_vram_gb()
                jobs_to_fetch = min(MAX_CONCURRENCY, int(free_vram / 2.0)) if free_vram > 0 else MAX_CONCURRENCY
                jobs_to_fetch = max(1, jobs_to_fetch)
                
                jobs = await fetch_jobs(session, jobs_to_fetch)
                
                if jobs:
                    tasks = []
                    for job in jobs:
                        async with semaphore:
                            tasks.append(process_job(job, session))
                    await asyncio.gather(*tasks)
                else:
                    await asyncio.sleep(POLL_INTERVAL)
            except KeyboardInterrupt:
                logger.info("Received interrupt signal, shutting down...")
                break
            except Exception as e:
                logger.error(f"Error in worker loop: {e}", exc_info=True)
                await asyncio.sleep(POLL_INTERVAL)

def main():
    try:
        asyncio.run(worker_loop())
    except KeyboardInterrupt:
        logger.info("Orchestrator stopped")

if __name__ == '__main__':
    main()

