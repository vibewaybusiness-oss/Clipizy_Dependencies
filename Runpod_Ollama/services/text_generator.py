import os
import asyncio
import aiohttp
import json
import time
from typing import Dict, Optional

from services.request_logger import log_request

OLLAMA_BASE_URL = os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434')
OLLAMA_MODEL = os.getenv('OLLAMA_MODEL', 'qwen3:4b')
OLLAMA_TIMEOUT = int(os.getenv('OLLAMA_TIMEOUT', '55'))

async def run_inference(job: Dict, work_dir: str, cache_dir: str) -> Dict:
    if not isinstance(job, dict):
        raise ValueError(f"Job must be a dict, got {type(job)}")
    
    inputs = job.get('inputs', {}) if isinstance(job, dict) else {}
    if not isinstance(inputs, dict):
        inputs = {}
    
    prompt = inputs.get('prompt', '') if isinstance(inputs, dict) else ''
    
    if not prompt:
        raise ValueError("Missing 'prompt' in job inputs")
    
    model = inputs.get('model', OLLAMA_MODEL) if isinstance(inputs, dict) else OLLAMA_MODEL
    
    timeout = aiohttp.ClientTimeout(total=OLLAMA_TIMEOUT, connect=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        url = f"{OLLAMA_BASE_URL}/api/generate"
        
        payload = {
            'model': model,
            'prompt': prompt,
            'stream': False
        }
        
        if isinstance(inputs, dict) and 'max_tokens' in inputs:
            payload['options'] = {'num_predict': inputs['max_tokens']}
        
        start_time = time.time()
        error = None
        response_status = None
        response_data = None
        
        try:
            async with session.post(url, json=payload) as response:
                response_status = response.status
                if response.status != 200:
                    error_text = await response.text()
                    error = f"Ollama API error: {response.status} - {error_text}"
                    log_request(
                        url=url,
                        method='POST',
                        payload=payload,
                        response_status=response_status,
                        error=error,
                        duration_ms=(time.time() - start_time) * 1000
                    )
                    raise RuntimeError(error)
                
                result = await response.json()
                response_data = result
                
                if isinstance(result, dict):
                    generated_text = result.get('response', '')
                elif isinstance(result, list) and len(result) > 0:
                    first_item = result[0]
                    if isinstance(first_item, dict):
                        generated_text = first_item.get('response', '')
                    else:
                        generated_text = str(first_item) if first_item else ''
                else:
                    generated_text = str(result) if result else ''
                
                log_request(
                    url=url,
                    method='POST',
                    payload=payload,
                    response_status=response_status,
                    response_data=response_data,
                    duration_ms=(time.time() - start_time) * 1000
                )
        except asyncio.TimeoutError:
            error = f"Ollama API request timed out after {OLLAMA_TIMEOUT} seconds"
            log_request(
                url=url,
                method='POST',
                payload=payload,
                error=error,
                duration_ms=(time.time() - start_time) * 1000
            )
            raise RuntimeError(error)
        except aiohttp.ServerTimeoutError:
            error = f"Ollama API request timed out after {OLLAMA_TIMEOUT} seconds"
            log_request(
                url=url,
                method='POST',
                payload=payload,
                error=error,
                duration_ms=(time.time() - start_time) * 1000
            )
            raise RuntimeError(error)
        except aiohttp.ClientError as e:
            error = f"Ollama API connection error: {str(e)}"
            log_request(
                url=url,
                method='POST',
                payload=payload,
                error=error,
                duration_ms=(time.time() - start_time) * 1000
            )
            raise RuntimeError(error)
        except Exception as e:
            error = f"Unexpected error: {str(e)}"
            log_request(
                url=url,
                method='POST',
                payload=payload,
                response_status=response_status,
                error=error,
                duration_ms=(time.time() - start_time) * 1000
            )
            raise
    
    return {
        'status': 'success',
        'output': {
            'text': generated_text,
            'model': model
        }
    }

def process_text_generator_job(job: Dict) -> Dict:
    import asyncio
    return asyncio.run(run_inference(job, '', ''))

