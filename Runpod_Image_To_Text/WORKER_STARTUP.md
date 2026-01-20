# Worker Startup and Readiness Checks

## Overview

The pod worker has been updated to wait for Ollama to be fully ready before accepting jobs. This prevents jobs from failing due to Ollama still initializing.

## Readiness Checks

### Ollama Service

The worker performs the following checks before starting:

1. **Health Check**: Verifies Ollama at `http://localhost:11434/` is responding
2. **Service Verification**: Checks for "Ollama is running" message
3. **Retry Logic**: Up to 60 attempts with 5-second intervals (5 minutes total)

### Startup Sequence

```
1. Worker starts
2. Wait for Ollama service ⏳
3. Check Ollama health endpoint
4. Initialize worker modules ✅
5. Setup Ollama instances (if needed)
6. Begin polling for jobs 🚀
```

## Configuration

### Environment Variables

- `OLLAMA_BASE_PORT`: Base port for Ollama instances (default: `11434`)
- `POLL_INTERVAL`: Job polling interval in seconds (default: `2.0`)
- `MAX_CONCURRENCY`: Maximum concurrent jobs (default: `2`)
- `OLLAMA_MODEL`: Model to use (e.g., `llama3.2:latest`)

### Readiness Settings

You can adjust the readiness check behavior in `pod_worker.py`:

```python
async def wait_for_ollama_ready(max_retries=60, retry_interval=5):
    # max_retries: Maximum number of attempts (default: 60)
    # retry_interval: Seconds between attempts (default: 5)
```

## Logs

Watch for these log messages during startup:

```
[pod-id] ⏳ Waiting for Ollama service to be ready at port 11434...
[pod-id] ⏳ Ollama not ready yet, waiting... (attempt 1/60)
[pod-id] ⏳ Still waiting for Ollama... (attempt 10/60)
[pod-id] ✅ Ollama service is ready!
[pod-id] 🔍 Verifying worker modules...
[pod-id] ✅ text_generator ready (function: process_text_generator_job)
[pod-id] 🚀 Worker started with concurrency=2
```

## Troubleshooting

### Worker starts but no jobs are processed

1. Check Ollama is running:
   ```bash
   curl http://localhost:11434/
   ```

2. Check Ollama models:
   ```bash
   curl http://localhost:11434/api/tags
   ```

3. Check worker logs for readiness messages

### Worker times out waiting for Ollama

If the worker times out after 5 minutes:

1. Check Ollama logs for errors
2. Ensure Ollama is installed and in PATH
3. Verify the model is downloaded
4. Increase `max_retries` or `retry_interval` if needed

### Jobs fail immediately after startup

If jobs fail right after the worker starts:

1. The readiness check may have passed too early
2. Verify model is fully loaded:
   ```bash
   curl http://localhost:11434/api/tags
   ```
3. Check Ollama logs for initialization errors
4. Ensure the model specified in env vars exists

## Ollama Instances

The text_generator module manages multiple Ollama instances:

- Each instance runs on a different port (11434, 11435, etc.)
- The worker automatically sets up instances based on demand
- Each instance is verified before use with `ensure_ollama_ready()`

## Best Practices

1. **Always wait for services**: Don't remove the readiness checks
2. **Monitor startup logs**: Watch for "✅ ready" messages before expecting job processing
3. **Pre-pull models**: Download models before starting the worker:
   ```bash
   ollama pull llama3.2:latest
   ```
4. **Test with a warm start**: Ensure the worker can process jobs after restart
5. **Configure concurrency**: Set MAX_CONCURRENCY based on available resources








