import os
import json
import subprocess
import tempfile
import shutil
from videomaker.videomaker import run_inference

def generate_test_media(test_dir: str):
    media_dir = os.path.join(test_dir, 'test_media')
    os.makedirs(media_dir, exist_ok=True)
    
    bg_video = os.path.join(media_dir, 'bg.mp4')
    logo_image = os.path.join(media_dir, 'logo.png')
    greenscreen_video = os.path.join(media_dir, 'person_green.mp4')
    
    subprocess.run([
        'ffmpeg', '-y',
        '-f', 'lavfi',
        '-i', 'color=c=blue:s=1920x1080:r=30:d=10',
        '-pix_fmt', 'yuv420p',
        bg_video
    ], check=True, capture_output=True)
    
    subprocess.run([
        'ffmpeg', '-y',
        '-f', 'lavfi',
        '-i', 'color=c=red:s=200x200:r=1:d=1',
        '-pix_fmt', 'yuv420p',
        logo_image
    ], check=True, capture_output=True)
    
    subprocess.run([
        'ffmpeg', '-y',
        '-f', 'lavfi',
        '-i', 'color=c=0x00FF00:s=800x600:r=30:d=7',
        '-vf', 'drawtext=text=Person:fontsize=60:fontcolor=white:x=(w-text_w)/2:y=(h-text_h)/2',
        '-pix_fmt', 'yuv420p',
        greenscreen_video
    ], check=True, capture_output=True)
    
    bg_audio = os.path.join(media_dir, 'bg.aac')
    vo_audio = os.path.join(media_dir, 'vo.aac')
    click_audio = os.path.join(media_dir, 'click.wav')
    
    subprocess.run([
        'ffmpeg', '-y',
        '-f', 'lavfi',
        '-i', 'sine=frequency=440:duration=10',
        '-c:a', 'aac',
        '-b:a', '128k',
        '-ar', '44100',
        bg_audio
    ], check=True, capture_output=True)
    
    subprocess.run([
        'ffmpeg', '-y',
        '-f', 'lavfi',
        '-i', 'sine=frequency=880:duration=8',
        '-c:a', 'aac',
        '-b:a', '128k',
        '-ar', '44100',
        vo_audio
    ], check=True, capture_output=True)
    
    subprocess.run([
        'ffmpeg', '-y',
        '-f', 'lavfi',
        '-i', 'sine=frequency=2000:duration=0.4',
        '-c:a', 'pcm_s16le',
        '-ar', '44100',
        click_audio
    ], check=True, capture_output=True)
    
    return {
        'bg_video': bg_video,
        'logo_image': logo_image,
        'greenscreen_video': greenscreen_video,
        'bg_audio': bg_audio,
        'vo_audio': vo_audio,
        'click_audio': click_audio
    }

def create_test_template(media_paths: dict, test_dir: str) -> str:
    template = {
        "canvas": {
            "width": 1920,
            "height": 1080,
            "fps": 30,
            "background": "black"
        },
        "scenes": [
            {
                "id": "scene_1",
                "duration": 10,
                "canvas": {
                    "width": 1920,
                    "height": 1080
                },
                "media_layers": [
                    {
                        "id": "bg",
                        "type": "video",
                        "src": media_paths['bg_video'],
                        "start": 0,
                        "end": 10,
                        "fit": "cover",
                        "fade_in": 0.5,
                        "fade_out": 0.5
                    },
                    {
                        "id": "logo",
                        "type": "image",
                        "src": media_paths['logo_image'],
                        "start": 1,
                        "end": 9,
                        "x": 50,
                        "y": 50,
                        "opacity": 0.9
                    },
                    {
                        "id": "greenscreen_person",
                        "type": "greenscreen_video",
                        "src": media_paths['greenscreen_video'],
                        "start": 2,
                        "end": 9,
                        "chroma_key": {
                            "color": "0x00FF00",
                            "similarity": 0.12,
                            "blend": 0.0
                        }
                    },
                    {
                        "id": "headline",
                        "type": "text",
                        "text": "Hello world!",
                        "start": 1,
                        "end": 4,
                        "x": "(w-text_w)/2",
                        "y": "80",
                        "fontsize": 54,
                        "fontcolor": "white"
                    },
                    {
                        "id": "white_flash",
                        "type": "white_screen",
                        "start": 5,
                        "end": 5.5,
                        "fade_in": 0.1,
                        "fade_out": 0.1
                    }
                ],
                "audio_tracks": {
                    "music": [
                        {
                            "src": media_paths['bg_audio'],
                            "start": 0,
                            "end": 10,
                            "volume": 0.7
                        }
                    ],
                    "voiceover": [
                        {
                            "src": media_paths['vo_audio'],
                            "start": 1,
                            "end": 9,
                            "volume": 1.0
                        }
                    ],
                    "sound_effects": [
                        {
                            "src": media_paths['click_audio'],
                            "start": 3,
                            "end": 3.4,
                            "volume": 1.0
                        }
                    ]
                },
                "subtitles": [
                    { "start": 1, "end": 3, "text": "This is the intro" }
                ],
                "transition_out": {
                    "type": "fade",
                    "duration": 1
                }
            }
        ]
    }
    
    template_path = os.path.join(test_dir, 'test_template.json')
    with open(template_path, 'w') as f:
        json.dump(template, f, indent=2)
    
    return template_path

def main():
    test_dir = os.path.join(os.path.dirname(__file__), 'test_output')
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir)
    os.makedirs(test_dir, exist_ok=True)
    
    print("Generating test media...")
    media_paths = generate_test_media(test_dir)
    
    print("Creating test template...")
    template_path = create_test_template(media_paths, test_dir)
    
    work_dir = os.path.join(test_dir, 'work')
    cache_dir = os.path.join(test_dir, 'cache')
    output_path = os.path.join(test_dir, 'final_output.mp4')
    
    job = {
        'id': 'test_job',
        'input': {
            'template_s3': template_path,
            'output_s3': output_path
        }
    }
    
    print("Running videomaker pipeline...")
    try:
        result = run_inference(job, work_dir, cache_dir)
        print(f"Success! Output: {result.get('output_url', output_path)}")
        
        if os.path.exists(output_path):
            file_size = os.path.getsize(output_path)
            print(f"Output file size: {file_size} bytes")
            print(f"Output file exists at: {output_path}")
            return True
        else:
            print("ERROR: Output file was not created!")
            return False
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    success = main()
    exit(0 if success else 1)

