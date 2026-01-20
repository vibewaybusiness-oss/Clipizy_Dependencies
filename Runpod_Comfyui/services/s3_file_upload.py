import os
import requests
import uuid
import shutil
import json
import re
from urllib.parse import urlparse, unquote
from typing import Optional, Dict, List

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

def extract_keywords_from_prompt(prompt: str) -> List[str]:
    """Extract keywords from prompt text
    
    Args:
        prompt: Prompt text string
    
    Returns:
        List of keyword strings
    """
    if not prompt:
        return []
    
    stop_words = {'a', 'an', 'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'should', 'could', 'may', 'might', 'must', 'can', 'this', 'that', 'these', 'those', 'i', 'you', 'he', 'she', 'it', 'we', 'they', 'what', 'which', 'who', 'whom', 'whose', 'where', 'when', 'why', 'how', 'all', 'each', 'every', 'both', 'few', 'more', 'most', 'other', 'some', 'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than', 'too', 'very', 's', 't', 'can', 'will', 'just', 'don', 'should', 'now'}
    
    prompt_lower = prompt.lower()
    
    words = re.findall(r'\b[a-zA-Z]{2,}\b', prompt_lower)
    
    keywords = [word for word in words if word not in stop_words and len(word) >= 2]
    
    unique_keywords = list(dict.fromkeys(keywords))
    
    return unique_keywords[:50]

def upload_to_s3(local_path: str, s3_url: str, metadata: Optional[Dict[str, str]] = None) -> str:
    """Upload file to S3 using boto3 with proper AWS credentials
    
    Args:
        local_path: Local file path to upload
        s3_url: S3 URL destination
        metadata: Optional metadata dictionary. Keys should be lowercase without x-amz-meta- prefix
                 (boto3 automatically adds x-amz-meta- prefix). Values must be strings or will be JSON-encoded.
                 S3 stores metadata keys in lowercase.
    
    Returns:
        S3 URL
    """
    if not BOTO3_AVAILABLE:
        error_msg = "boto3 is required for S3 uploads. Install it with: pip install boto3"
        if _BOTO3_ERROR:
            error_msg += f"\nOriginal error: {_BOTO3_ERROR}"
        raise ImportError(error_msg)
    
    bucket, key = parse_s3_url(s3_url)
    
    s3_client = _get_s3_client()
    
    if metadata and len(metadata) > 0:
        s3_metadata = {}
        for k, v in metadata.items():
            if v is None:
                continue
            
            key_clean = k.strip()
            if key_clean.startswith('x-amz-meta-'):
                key_clean = key_clean[11:]
            
            key_lower = key_clean.lower()
            
            if not key_lower:
                continue
            
            key_lower = re.sub(r'[^a-z0-9_-]', '_', key_lower)
            
            if isinstance(v, list):
                value_str = json.dumps(v, ensure_ascii=False)
            elif isinstance(v, dict):
                value_str = json.dumps(v, ensure_ascii=False)
            else:
                value_str = str(v)
            
            if value_str and len(value_str) > 0:
                s3_metadata[key_lower] = value_str
        
        if s3_metadata and len(s3_metadata) > 0:
            with open(local_path, 'rb') as f:
                file_data = f.read()
            
            put_kwargs = {
                'Bucket': bucket,
                'Key': key,
                'Body': file_data,
                'Metadata': s3_metadata
            }
            
            file_ext = os.path.splitext(local_path)[1].lower()
            content_types = {
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.png': 'image/png',
                '.gif': 'image/gif',
                '.webp': 'image/webp',
                '.mp4': 'video/mp4',
                '.webm': 'video/webm',
                '.mp3': 'audio/mpeg',
                '.wav': 'audio/wav'
            }
            if file_ext in content_types:
                put_kwargs['ContentType'] = content_types[file_ext]
            
            response = s3_client.put_object(**put_kwargs)
        else:
            s3_client.upload_file(local_path, bucket, key)
    else:
        s3_client.upload_file(local_path, bucket, key)
    
    return s3_url

def get_gallery_s3_url_template(bucket: str, user_id: str, generation_type: str, file_uid: Optional[str] = None) -> str:
    """Generate S3 URL template for gallery generations
    
    Path structure: {bucket}/users/{user_id}/gallery/generations/{generation_type}/{file_uid}
    
    Args:
        bucket: S3 bucket name
        user_id: User ID
        generation_type: Type of generation (audio, image, video)
        file_uid: Optional file UID. If not provided, returns template without file_uid
    
    Returns:
        S3 URL in format: s3://bucket/users/{user_id}/gallery/generations/{generation_type}/{file_uid}
    """
    if not file_uid:
        return f"s3://{bucket}/users/{user_id}/gallery/generations/{generation_type}/"
    return f"s3://{bucket}/users/{user_id}/gallery/generations/{generation_type}/{file_uid}"

def upload_generation_output(
    local_path: str,
    bucket: str,
    user_id: str,
    generation_type: str,
    file_uid: Optional[str] = None,
    file_path: Optional[str] = None,
    preserve_extension: bool = True,
    prompt: Optional[str] = None,
    negative_prompt: Optional[str] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    steps: Optional[int] = None,
    cfg: Optional[float] = None,
    seed: Optional[int] = None,
    model: Optional[str] = None,
    context: Optional[str] = None,
    resolution: Optional[str] = None,
    dimensions: Optional[str] = None,
    chat_id: Optional[str] = None,
    project_id: Optional[str] = None,
    orientation: Optional[str] = None,
    quality: Optional[str] = None,
    guidance: Optional[float] = None
) -> str:
    """Upload generation output to S3 or save locally
    
    Args:
        local_path: Local file path to upload
        bucket: S3 bucket name
        user_id: User ID
        generation_type: Type of generation (audio, image, video)
        file_uid: File UID. If not provided, generates a UUID
        file_path: If provided, saves file locally instead of uploading to S3
        preserve_extension: If True, preserves original file extension in S3 key
        prompt: Optional prompt text (will be converted to keywords)
        negative_prompt: Optional negative prompt text
        width: Optional image/video width
        height: Optional image/video height
        steps: Optional number of generation steps
        cfg: Optional CFG scale value
        seed: Optional seed value
        model: Optional model name
        context: Optional context (e.g., 'next_scene', 'inpaint')
        resolution: Optional resolution string (e.g., '1024x1024')
        dimensions: Optional dimensions string (alternative to width/height)
        chat_id: Optional chat ID
        project_id: Optional project ID
        orientation: Optional orientation
        quality: Optional quality
        guidance: Optional guidance scale
    
    Returns:
        S3 URL if uploaded to S3, or local file path if file_path was provided
    """
    if not os.path.exists(local_path):
        raise FileNotFoundError(f"Local file not found: {local_path}")
    
    if file_path:
        os.makedirs(os.path.dirname(file_path) if os.path.dirname(file_path) else '.', exist_ok=True)
        shutil.copy2(local_path, file_path)
        return file_path
    
    if not file_uid:
        file_uid = str(uuid.uuid4())
    
    if preserve_extension:
        original_ext = os.path.splitext(os.path.basename(local_path))[1]
        if original_ext and not file_uid.endswith(original_ext):
            file_uid = f"{file_uid}{original_ext}"
    
    s3_url = get_gallery_s3_url_template(bucket, user_id, generation_type, file_uid)
    
    metadata = {}
    
    if prompt:
        keywords = extract_keywords_from_prompt(prompt)
        if keywords:
            metadata['keywords'] = keywords
    
    if negative_prompt:
        metadata['negative_prompt'] = negative_prompt
    
    if width is not None:
        metadata['width'] = str(width)
    
    if height is not None:
        metadata['height'] = str(height)
    
    if steps is not None:
        metadata['steps'] = str(steps)
    
    if cfg is not None:
        metadata['cfg'] = str(cfg)
    
    if seed is not None:
        metadata['seed'] = str(seed)
    
    if model:
        metadata['model'] = model
    
    if context:
        metadata['context'] = context
    
    if resolution:
        metadata['resolution'] = resolution
    
    if dimensions:
        metadata['dimensions'] = dimensions
    
    if not dimensions and width is not None and height is not None:
        dimensions = f"{width}x{height}"
        metadata['dimensions'] = dimensions

    if chat_id:
        metadata['chat_id'] = chat_id
    
    if project_id:
        metadata['project_id'] = project_id
    
    if orientation:
        metadata['orientation'] = orientation
    
    if quality:
        metadata['quality'] = quality
    
    if guidance is not None:
        metadata['guidance'] = str(guidance)
    
    return upload_to_s3(local_path, s3_url, metadata=metadata if metadata else None)

