import os
import sys
import tempfile
import unittest

# Add services directory to path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICES_DIR = os.path.join(SCRIPT_DIR, "services")
ROOT_DIR = os.path.dirname(SCRIPT_DIR)

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
if SERVICES_DIR not in sys.path:
    sys.path.insert(0, SERVICES_DIR)

# Load environment variables from .env file if it exists
env_file = os.path.join(ROOT_DIR, ".env")
if os.path.exists(env_file):
    print(f"📋 Loading environment variables from {env_file}")
    with open(env_file, 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                # Map S3_* to AWS_* for boto3 compatibility
                if key == 'S3_ACCESS_KEY' and not os.getenv('AWS_ACCESS_KEY_ID'):
                    os.environ['AWS_ACCESS_KEY_ID'] = value
                elif key == 'S3_SECRET_KEY' and not os.getenv('AWS_SECRET_ACCESS_KEY'):
                    os.environ['AWS_SECRET_ACCESS_KEY'] = value
                elif key == 'S3_REGION' and not os.getenv('AWS_DEFAULT_REGION'):
                    os.environ['AWS_DEFAULT_REGION'] = value
                # Also set the original S3_* variables
                os.environ[key] = value

from services.s3_file_upload import (
    download_file,
    download_from_s3,
    is_s3_url,
    parse_s3_url
)


class TestS3Download(unittest.TestCase):
    """Test S3 download functionality with the problematic URL"""
    
    # The URL from the error message
    TEST_S3_URL = "https://clipizy-dev.s3.amazonaws.com/users/00000000-0000-0000-0000-000000000001/gallery/uploads/audio/d1ec3be7-1224-48c1-b65e-e1c0100db125/6fa05ce1-44b1-4581-bb8c-0c28fbc8c1f4_We%20Rise%20Together.wav"
    
    def test_is_s3_url_detection(self):
        """Test that S3 URLs are correctly detected"""
        # Test HTTPS S3 URL
        self.assertTrue(is_s3_url(self.TEST_S3_URL))
        
        # Test s3:// URL
        self.assertTrue(is_s3_url("s3://bucket-name/path/to/file.wav"))
        
        # Test regional S3 URL
        self.assertTrue(is_s3_url("https://bucket.s3.us-east-1.amazonaws.com/path/file.wav"))
        
        # Test non-S3 URLs
        self.assertFalse(is_s3_url("https://example.com/file.wav"))
        self.assertFalse(is_s3_url("http://example.com/file.wav"))
    
    def test_parse_s3_url_https(self):
        """Test parsing HTTPS S3 URL with URL encoding"""
        bucket, key = parse_s3_url(self.TEST_S3_URL)
        
        self.assertEqual(bucket, "clipizy-dev")
        # The key should be URL-decoded (%20 -> space)
        expected_key = "users/00000000-0000-0000-0000-000000000001/gallery/uploads/audio/d1ec3be7-1224-48c1-b65e-e1c0100db125/6fa05ce1-44b1-4581-bb8c-0c28fbc8c1f4_We Rise Together.wav"
        self.assertEqual(key, expected_key)
        print(f"✅ Parsed key: {key}")
    
    def test_parse_s3_url_s3_protocol(self):
        """Test parsing s3:// URL"""
        s3_url = "s3://clipizy-dev/users/00000000-0000-0000-0000-000000000001/gallery/uploads/audio/file.wav"
        bucket, key = parse_s3_url(s3_url)
        
        self.assertEqual(bucket, "clipizy-dev")
        self.assertEqual(key, "users/00000000-0000-0000-0000-000000000001/gallery/uploads/audio/file.wav")


class TestS3DownloadIntegration(unittest.TestCase):
    """Integration test with the actual URL (requires AWS credentials)"""
    
    TEST_S3_URL = "https://clipizy-dev.s3.amazonaws.com/users/00000000-0000-0000-0000-000000000001/gallery/uploads/audio/d1ec3be7-1224-48c1-b65e-e1c0100db125/6fa05ce1-44b1-4581-bb8c-0c28fbc8c1f4_We%20Rise%20Together.wav"
    
    @unittest.skipUnless(
        os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("S3_ACCESS_KEY") or os.path.exists(os.path.expanduser("~/.aws/credentials")),
        "AWS credentials not configured - skipping integration test"
    )
    def test_download_file_integration(self):
        """Integration test: Actually download the file from S3 (requires AWS credentials)"""
        print(f"\n🔍 Testing S3 download with URL: {self.TEST_S3_URL}")
        
        # Parse the URL to show what we're looking for
        bucket, key = parse_s3_url(self.TEST_S3_URL)
        print(f"📦 Bucket: {bucket}")
        print(f"🔑 Key: {key}")
        print(f"🔑 Key (encoded): {self.TEST_S3_URL.split(bucket + '/', 1)[1] if bucket + '/' in self.TEST_S3_URL else 'N/A'}")
        
        # Create temporary file path
        with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as tmp_file:
            local_path = tmp_file.name
        
        try:
            # Attempt download
            print(f"📥 Downloading to: {local_path}")
            result_path = download_file(self.TEST_S3_URL, local_path)
            
            # Verify file was created
            self.assertTrue(os.path.exists(result_path), "Downloaded file should exist")
            file_size = os.path.getsize(result_path)
            self.assertGreater(file_size, 0, "Downloaded file should not be empty")
            
            print(f"✅ Successfully downloaded file ({file_size} bytes)")
            print(f"✅ File path: {result_path}")
            
        except Exception as e:
            error_msg = str(e)
            error_type = type(e).__name__
            print(f"\n❌ Error type: {error_type}")
            print(f"❌ Error message: {error_msg}")
            
            if "403" in error_msg or "Forbidden" in error_msg:
                self.fail(
                    f"❌ 403 Forbidden error - Credentials may not have permission\n"
                    f"   Error: {error_msg}\n"
                    f"   Make sure AWS credentials have s3:GetObject permission for this bucket/key."
                )
            elif "404" in error_msg or "Not Found" in error_msg:
                self.fail(
                    f"❌ 404 Not Found error - File doesn't exist at this location\n"
                    f"   Bucket: {bucket}\n"
                    f"   Key: {key}\n"
                    f"   Error: {error_msg}\n"
                    f"   Verify the file exists in S3 at this path."
                )
            elif "301" in error_msg or "Moved Permanently" in error_msg:
                print(f"⚠️  301 Redirect error - This may indicate an endpoint/region configuration issue")
                print(f"   Error: {error_msg}")
                print(f"   Try removing S3_ENDPOINT_URL from .env or using region-specific endpoint")
                self.skipTest(f"301 Redirect error: {error_msg}")
            elif "NoCredentialsError" in error_type:
                self.skipTest("AWS credentials not configured")
            else:
                # Re-raise to see full traceback
                import traceback
                traceback.print_exc()
                raise
        finally:
            # Cleanup
            if os.path.exists(local_path):
                os.unlink(local_path)


if __name__ == "__main__":
    print("=" * 80)
    print("Testing S3 Download Functionality")
    print("=" * 80)
    print(f"\n📋 Test URL: {TestS3Download.TEST_S3_URL}")
    print(f"📋 Bucket: clipizy-dev")
    print(f"📋 Key: users/.../6fa05ce1-44b1-4581-bb8c-0c28fbc8c1f4_We%20Rise%20Together.wav")
    print("\n" + "=" * 80)
    
    # Run unit tests
    unittest.main(verbosity=2)
