This repository describes a GPU worker that takes a JSON “video template” from S3, renders a final video using FFmpeg (CUDA/NVENC), and uploads the result back to S3. Jobs are pulled from a backend queue by an asynchronous orchestrator.

This README summarizes the current implementation, file layout, data model, and how to run it.

1. Overview

Goal: build videos from structured JSON.
Key ideas:

Everything is scene-based: template.scenes = [...]

Each scene defines:

media_layers: videos, images, color/black/white screens, text layers, greenscreen layers

audio_tracks: music, voiceover, sfx, with overlaps

subtitles: timed captions

transition_out: how to transition to the next scene

optional per-scene canvas (width/height/fps/background)

Assets can come from local paths or from S3 via s3_url

Rendering happens on a GPU: ffmpeg -c:v h264_nvenc

Orchestrator creates a per-job working directory and per-job S3 cache, cleans up on success

2. Directory Layout
videomaker/
 ├── orchestrator.py          # async worker loop, fetches jobs, manages per-job dirs
 └── videomaker/
      ├── __init__.py
      ├── videomaker.py       # job entrypoint: download template, render, upload
      ├── video.py            # scene rendering, transitions, ffmpeg graph
      ├── audio.py            # audio flattening, mixing, ducking
      ├── validation.py       # basic template validation
      └── s3_utils.py         # S3 download/upload + simple cache


You can mount this in a container and run orchestrator.py as the main process.

3. JSON Template Structure (current)

Minimal shape expected by the renderer:

{
  "canvas": {
    "width": 1080,
    "height": 1920,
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
          "s3_url": "s3://bucket/assets/bg.mp4",
          "start": 0,
          "end": 10,
          "fit": "cover",
          "fade_in": 0.5,
          "fade_out": 0.5
        },
        {
          "id": "logo",
          "type": "image",
          "s3_url": "s3://bucket/assets/logo.png",
          "start": 1,
          "end": 9,
          "x": 50,
          "y": 50,
          "opacity": 0.9
        },
        {
          "id": "greenscreen_person",
          "type": "greenscreen_video",
          "s3_url": "s3://bucket/assets/person_green.mp4",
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
            "src": "s3://bucket/audio/bg.mp3",
            "start": 0,
            "end": 10,
            "volume": 0.7
          }
        ],
        "voiceover": [
          {
            "src": "s3://bucket/audio/vo.mp3",
            "start": 1,
            "end": 9,
            "volume": 1.0
          }
        ],
        "sound_effects": [
          {
            "src": "s3://bucket/audio/click.wav",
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


Notes:

scene-level canvas overrides template-level canvas

media can specify fit: contain | cover | stretch

media can specify fade_in, fade_out, opacity, rotate_deg

text layers are rendered via drawtext (no external file needed)

color layers: black_screen, white_screen, color

4. What the Renderer Does (video.py)

The renderer:

Reads template

Validates basic shape (validation.py)

For each scene:

builds a base canvas with color=c=...:s=WxH:r=fps:d=scene_duration

downloads S3 assets into a provided cache dir (per-job)

adds each media layer:

if remote: uses cached local path

normalizes to canvas size (contain/cover/stretch)

optional chroma key (greenscreen)

optional rotation

optional opacity

optional per-layer fade in/out

shifts it to the correct start time

overlays on base using overlay=enable='between(t,scene_start,scene_end)'

adds text layers with drawtext and time-based enable

adds subtitles from JSON via temporary SRT

flattens audio:

per-track mixing

ducking music when voiceover present (sidechaincompress)

final amix

exports the scene to an intermediate MP4 via CUDA:

ffmpeg ... -c:v h264_nvenc -preset p5 -pix_fmt yuv420p -c:a aac ...


After all scenes are rendered: merges them sequentially

if transition_out.type is fade or crossfade: uses xfade + acrossfade

else: re-encodes concat

Writes final file to the job directory.

You can call it directly:

python -m videomaker.video template.json output.mp4


(Assuming PYTHONPATH is set to repo root.)

5. What the Audio Layer Does (audio.py)

Collects all tracks: music, voiceover, sound_effects, plus any extra tracks you add

Each clip:

trimmed to (end - start)

PTS reset

volume applied

delayed to the clip’s scene start

Clips of the same track are mixed

If both music and voiceover exist, music is sidechain-compressed (ducked) under the VO

Everything is amixed into one scene audio stream

This keeps overlaps working across all tracks.

6. S3 I/O and Caching (s3_utils.py)

download_with_cache(s3_url, cache_dir):

hashes the S3 URL

downloads once into <cache_dir>/<hash>

reuse for other layers / scenes

upload_file_to_s3(local_path, s3_url) uploads the final rendered file

This is important because the same asset can appear in multiple scenes

7. Worker Entrypoint (videomaker/videomaker.py)

This is the function the orchestrator calls:

def run_inference(job: dict, work_dir: str, cache_dir: str):
    # 1. download template.json from S3 (job.input.template_s3)
    # 2. render to work_dir/output.mp4
    # 3. upload to job.input.output_s3
    # 4. return {"status": "success", "output_url": "..."}


Expected job payload (from backend):

{
  "id": "job_123",
  "name": "videomaker",
  "input": {
    "uid": "user_abc_123",
    "template_s3": "s3://bucket/templates/video.json",
    "output_s3": "s3://bucket/outputs/video.mp4"
  }
}


The worker does not decide paths; the orchestrator gives it work_dir and cache_dir.

8. Orchestrator (orchestrator.py)

This is the long-running GPU worker:

pulls jobs from BACKEND_URL/queue/next

checks GPU free VRAM to decide how many jobs to pull

for each job:

creates /tmp/jobs/{uid}

creates /tmp/jobs/{uid}/s3cache

calls the module function: videomaker.videomaker.run_inference(job, job_dir, cache_dir)

on success:

reports completion to backend

deletes the job folder to free space

on failure:

reports error

keeps the folder (debug)

Environment variables:

BACKEND_URL=https://your-backend/api
WORKFLOW_API_KEY=...
POD_ID=pod-1
MAX_CONCURRENCY=4
POLL_INTERVAL=2.0
WORK_ROOT=/tmp/jobs


Run:

python orchestrator.py


Requires: torch, aiohttp.

9. Runtime Requirements

FFmpeg with:

h264_nvenc (NVIDIA)

xfade, chromakey, drawtext (needs libfreetype, libavfilter)

Python 3.9+

boto3 (for S3)

torch (only for checking GPU memory)

A GPU with NVIDIA drivers compatible with your FFmpeg build

If h264_nvenc is missing, FFmpeg calls will fail — right now we surface this as a Python exception.

10. Current Features

✅ Scene-based rendering

✅ Per-scene canvas (size, fps, background)

✅ Mixed media layers with time windows

✅ Images/video, black/white/color layers

✅ Text layers via drawtext

✅ Per-layer fade in/out

✅ Per-layer opacity

✅ Per-layer rotation

✅ Chroma-key / greenscreen overlay

✅ Subtitles from JSON → SRT → burn-in

✅ Multi-track audio with overlaps

✅ Music ducking under voiceover

✅ Scene-to-scene transitions (fade/crossfade)

✅ S3 download/upload

✅ Per-job working dir and S3 cache

✅ Cleanup on success

11. Things to Improve Later

better error messages from ffmpeg (parse stderr)

safer path handling for fonts (drawtext)

optional passthrough (no re-encode) for concat when possible

GPU health reporting to backend

plug-in effect system (so you don’t touch video.py for every new filter)