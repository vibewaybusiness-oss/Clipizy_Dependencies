import os
import hashlib
import boto3
from urllib.parse import urlparse
from typing import Optional

def hash_s3_url(s3_url: str) -> str:
    return hashlib.md5(s3_url.encode()).hexdigest()

def download_with_cache(s3_url: str, cache_dir: str) -> str:
    if not s3_url.startswith('s3://'):
        return s3_url
    
    url_hash = hash_s3_url(s3_url)
    cached_path = os.path.join(cache_dir, url_hash)
    
    if os.path.exists(cached_path):
        return cached_path
    
    os.makedirs(cache_dir, exist_ok=True)
    
    parsed = urlparse(s3_url)
    bucket = parsed.netloc
    key = parsed.path.lstrip('/')
    
    s3_client = boto3.client('s3')
    s3_client.download_file(bucket, key, cached_path)
    
    return cached_path

def upload_file_to_s3(local_path: str, s3_url: str) -> str:
    parsed = urlparse(s3_url)
    bucket = parsed.netloc
    key = parsed.path.lstrip('/')
    
    s3_client = boto3.client('s3')
    s3_client.upload_file(local_path, bucket, key)
    
    return s3_url

