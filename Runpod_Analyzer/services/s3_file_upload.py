import os
import requests
from urllib.parse import urlparse, unquote
from typing import Optional

# Try to import boto3, but handle gracefully if not available
_BOTO3_ERROR = None
try:
    import boto3
    # Verify boto3 has the client attribute (namespace package check)
    if not hasattr(boto3, 'client'):
        raise AttributeError("boto3 module does not have 'client' attribute. boto3 may not be properly installed.")
    BOTO3_AVAILABLE = True
except (ImportError, AttributeError) as e:
    BOTO3_AVAILABLE = False
    boto3 = None
    _BOTO3_ERROR = str(e)

def is_s3_url(url: str) -> bool:
    """Check if URL is an S3 URL (either s3:// or https://bucket.s3...amazonaws.com)"""
    if url.startswith('s3://'):
        return True
    
    parsed = urlparse(url)
    hostname = parsed.netloc.lower()
    
    # Check for S3 hostname patterns
    if '.s3.amazonaws.com' in hostname:
        return True
    if '.s3.' in hostname and 'amazonaws.com' in hostname:
        return True
    if hostname.endswith('.s3.amazonaws.com'):
        return True
    
    return False

def parse_s3_url(url: str) -> tuple[str, str]:
    """Parse S3 URL and return (bucket, key) tuple"""
    if url.startswith('s3://'):
        parsed = urlparse(url)
        bucket = parsed.netloc
        key = unquote(parsed.path.lstrip('/'))  # URL decode the key
        return bucket, key
    
    # Parse HTTPS S3 URL
    parsed = urlparse(url)
    hostname = parsed.netloc.lower()
    path = parsed.path.lstrip('/')
    
    # URL decode the path (handles %20, %2F, etc.)
    path = unquote(path)
    
    # Extract bucket from hostname (e.g., bucket.s3.amazonaws.com -> bucket)
    if '.s3.amazonaws.com' in hostname:
        bucket = hostname.split('.s3.amazonaws.com')[0]
    elif '.s3.' in hostname:
        # Format: bucket.s3.region.amazonaws.com
        bucket = hostname.split('.s3.')[0]
    else:
        raise ValueError(f"Could not extract bucket from S3 URL: {url}")
    
    return bucket, path

def download_file(url: str, local_path: str) -> str:
    if is_s3_url(url):
        return download_from_s3(url, local_path)
    elif url.startswith('http://') or url.startswith('https://'):
        return download_from_http(url, local_path)
    else:
        raise ValueError(f"Unsupported URL scheme: {url}")

def _get_s3_client():
    """Get configured boto3 S3 client with credentials from environment variables"""
    # Check for S3_* environment variables (custom naming) and map to AWS_*
    s3_access_key = os.getenv('S3_ACCESS_KEY') or os.getenv('AWS_ACCESS_KEY_ID')
    s3_secret_key = os.getenv('S3_SECRET_KEY') or os.getenv('AWS_SECRET_ACCESS_KEY')
    s3_region = os.getenv('S3_REGION') or os.getenv('AWS_DEFAULT_REGION') or os.getenv('AWS_REGION')
    s3_endpoint = os.getenv('S3_ENDPOINT_URL')
    
    # Configure client with credentials if provided
    client_kwargs = {}
    if s3_access_key and s3_secret_key:
        client_kwargs['aws_access_key_id'] = s3_access_key
        client_kwargs['aws_secret_access_key'] = s3_secret_key
    
    if s3_region:
        client_kwargs['region_name'] = s3_region
    
    # Only use endpoint_url if it's a custom endpoint (not the default AWS S3 endpoint)
    # The default https://s3.amazonaws.com can cause 301 redirects with regional buckets
    if s3_endpoint and s3_endpoint not in ['https://s3.amazonaws.com', 'http://s3.amazonaws.com']:
        client_kwargs['endpoint_url'] = s3_endpoint
    
    return boto3.client('s3', **client_kwargs)

def download_from_s3(s3_url: str, local_path: str) -> str:
    """Download file from S3 using boto3 with proper AWS credentials"""
    if not BOTO3_AVAILABLE:
        error_msg = "boto3 is required for S3 downloads. Install it with: pip install boto3"
        if _BOTO3_ERROR:
            error_msg += f"\nOriginal error: {_BOTO3_ERROR}"
        raise ImportError(error_msg)
    
    bucket, key = parse_s3_url(s3_url)
    
    os.makedirs(os.path.dirname(local_path), exist_ok=True)
    
    # Get configured S3 client with credentials from environment
    s3_client = _get_s3_client()
    s3_client.download_file(bucket, key, local_path)
    return local_path

def download_from_http(http_url: str, local_path: str) -> str:
    """Download file from HTTP/HTTPS URL"""
    os.makedirs(os.path.dirname(local_path), exist_ok=True)
    
    response = requests.get(http_url, stream=True)
    response.raise_for_status()
    
    with open(local_path, 'wb') as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)
    
    return local_path

def upload_to_s3(local_path: str, s3_url: str) -> str:
    """Upload file to S3 using boto3 with proper AWS credentials"""
    if not BOTO3_AVAILABLE:
        error_msg = "boto3 is required for S3 uploads. Install it with: pip install boto3"
        if _BOTO3_ERROR:
            error_msg += f"\nOriginal error: {_BOTO3_ERROR}"
        raise ImportError(error_msg)
    
    bucket, key = parse_s3_url(s3_url)
    
    # Get configured S3 client with credentials from environment
    s3_client = _get_s3_client()
    s3_client.upload_file(local_path, bucket, key)
    
    return s3_url

