# Music Analysis Service

A comprehensive music analysis system that combines audio signal processing, speech transcription, and semantic analysis to extract detailed insights from music tracks.

## Overview

This service performs deep analysis of audio files, extracting musical features, transcribing lyrics, detecting segments, and inferring genre, mood, and themes. It's designed to run on RunPod infrastructure as a worker service that processes jobs from a queue.

## Tech Stack

### Core Audio Processing
- **librosa** (0.11.0) - Audio analysis and feature extraction
  - Tempo/beat tracking, spectral analysis, MFCC, chroma, tonnetz
  - Harmonic/percussive separation, onset detection
- **soundfile** (0.13.1) - Audio I/O operations
- **numpy** (2.2.6) - Numerical computations
- **scipy** (1.15.3) - Signal processing (Gaussian filters, peak detection, Savitzky-Golay)
- **ruptures** (1.1.10) - Change point detection (optional)

### Speech Transcription
- **openai-whisper** (20250625) - Speech-to-text with word-level timestamps
  - Supports multiple model sizes (tiny, base, small, medium, large)
  - Optional distil-whisper for faster inference

### Machine Learning
- **torch** (2.5.1+cu121) - PyTorch for GPU acceleration
- **transformers** (4.57.1) - Hugging Face transformers (for Whisper)

### Infrastructure
- **aiohttp** (3.13.2) - Async HTTP client for job queue polling
- **boto3** - AWS S3 integration for file downloads
- **requests** (2.32.5) - HTTP file downloads
- **matplotlib** (3.10.7) - Optional visualization generation

## What's Analyzed

### Audio Features
- **Tempo & Rhythm**
  - BPM (beats per minute) with natural language descriptions
  - Beat and downbeat tracking
  - Time signature estimation (2/4, 3/4, 4/4, 6/8, etc.)
  - Measure duration and beat times
  
- **Spectral Characteristics**
  - Spectral centroid (brightness indicator)
  - Spectral rolloff
  - Spectral bandwidth
  - MFCC (13 coefficients) for timbral analysis
  
- **Harmonic Content**
  - Chroma features (12 pitch classes)
  - Tonnetz (harmonic relationships)
  - Harmonic vs percussive ratio
  - Estimated musical key
  
- **Energy Analysis**
  - RMS energy (mean, std, min, max, range)
  - Zero crossing rate
  - Energy categorization (low/medium/high)

### Segmentation
- **Automatic Segment Detection**
  - Dual analysis approach:
    - Tempo-based peak detection using BPM and phrase length
    - Moving average gap detection on RMS energy
  - Adaptive thresholding with robust z-score normalization
  - Multi-level peak detection (primary, secondary, high-energy)
  
- **Segment Alignment**
  - Aligns frequency-based segments to lyric timestamps
  - Ensures segment boundaries match lyric start times
  
- **Segment Merging**
  - Deep analysis combining:
    - Audio feature similarity (energy, spectral, MFCC, harmonic)
    - Words per minute similarity
    - Lyric gap analysis
    - Duration similarity
    - Relative energy assessment

### Transcription & Lyrics
- **Full Text Transcription**
  - Complete lyrics with timestamps
  - Word-level timestamps for precise timing
  - Language detection
  
- **Lyric Processing**
  - Segment-level lyrics with timing
  - Capitalization-based phrase splitting
  - Noise filtering (removes non-lyrical segments)
  - Timed lines output for synchronization

### Style & Semantic Analysis
- **Genre Inference**
  - Hip-hop/rap, pop, rock, EDM/dance, R&B/soul, spoken word
  - Based on keyword matching, tempo ranges, words-per-second
  
- **Mood Detection**
  - Reflective, energetic, melancholic, uplifting, romantic, aggressive, peaceful, nostalgic, mysterious, triumphant, dreamy
  - Extracted from lyrics using keyword matching
  
- **Theme Extraction**
  - Love/relationships, struggle/perseverance, identity/self-discovery, social commentary, celebration/joy, loss/grief, freedom/rebellion, nature/environment, spiritual/existential, urban life, work/ambition, family/home, travel/adventure, night/darkness, money/wealth
  
- **Narrative Analysis**
  - Point of view detection (first/second/third person)

## Architecture

### Service Components

```
services/
├── audio_analyzer.py      # Main entry point for analysis jobs
├── frequencies.py          # Core audio analysis and segmentation
├── merge_analysis.py        # Merges frequency analysis with transcription
├── analyzer_service.py      # Whisper transcription service
├── style_inference.py      # Genre/style classification
├── pod_worker.py           # RunPod worker that polls job queue
├── s3_file_upload.py        # S3 file download utilities
└── keywords.json           # Mood and theme keyword definitions
```

### Processing Pipeline

1. **Audio Loading**
   - Downloads audio from URL (HTTP/HTTPS or S3)
   - Loads with librosa at 22050 Hz sample rate
   - Normalizes audio

2. **Frequency Analysis** (`frequencies.py`)
   - Extracts comprehensive audio features
   - Detects musical segments using dual analysis
   - Analyzes each segment individually
   - Estimates time signature and measure structure

3. **Whisper Transcription** (`analyzer_service.py`)
   - Transcribes audio with word-level timestamps
   - Filters noise segments
   - Extracts full lyrics and segment-level text

4. **Alignment** (`merge_analysis.py`)
   - Aligns frequency-based segments to lyric boundaries
   - Ensures segment boundaries match lyric start times
   - Handles pre-lyric segments

5. **Deep Merging** (`merge_analysis.py`)
   - Analyzes segment similarity using multiple factors
   - Merges similar adjacent segments
   - Works with or without lyrics

6. **Style Inference** (`style_inference.py`)
   - Classifies genre from lyrics + audio features
   - Uses keyword matching, tempo, and words-per-second

7. **Semantic Analysis** (`merge_analysis.py`)
   - Extracts mood from lyrics using keyword matching
   - Identifies themes from lyrics
   - Detects narrative point of view

8. **Output Generation** (`merge_analysis.py`)
   - Creates LLM-optimized JSON structure
   - Includes track summary, timed lyrics, semantic analysis, segment analyses

### Output Format

The service generates a structured JSON output with:

```json
{
  "track_summary": {
    "duration_seconds": 180.5,
    "tempo_bpm": 120.0,
    "time_signature": "4/4",
    "segments_count": 8,
    "lyrics_segments_count": 15,
    "short_text_summary": "Hip Hop Rap",
    "segments_timing": {...}
  },
  "lyrics": [
    {
      "start_sec": 0.0,
      "end_sec": 14.5,
      "text": "First line of lyrics"
    }
  ],
  "semantic_analysis": {
    "primary_genre": "hip_hop_rap",
    "mood": ["reflective", "energetic"],
    "themes": ["identity and self-discovery", "struggle and perseverance"],
    "narrative_pov": "first person"
  },
  "segment_analyses": [
    {
      "segment_number": 1,
      "start_sec": 0.0,
      "end_sec": 14.5,
      "lyrics": "...",
      "section_type": "intro",
      "music_features": {
        "tempo_bpm": 120.0,
        "energy_level": "medium",
        "spectral_brightness": "neutral",
        "key": "C",
        "beat_count": 32,
        "character": "harmonic_dominant"
      }
    }
  ]
}
```

## Setup

### Prerequisites
- Python 3.8+
- CUDA-capable GPU (recommended for Whisper)
- AWS credentials (if using S3)

### Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure environment variables:
```bash
export BACKEND_URL="http://your-backend:8000"
export WORKFLOW_API_KEY="your-api-key"
export POD_ID="your-pod-id"
export WHISPER_MODEL="small"  # tiny, base, small, medium, large
export ANALYZER_VRAM_GB="2.0"  # VRAM limit for analyzer
export DEBUG="false"
```

3. Run the worker:
```bash
python services/pod_worker.py
```

Or use the provided scripts:
```bash
./start.sh
```

## Usage

### Job Input Format

The service expects jobs with the following input format:

```json
{
  "id": "job-123",
  "name": "audio_analyzer",
  "inputs": {
    "audio_url": "https://example.com/audio.wav",
    "s3_url": "s3://bucket/audio.wav",
    "audio_path": "/path/to/audio.wav"
  }
}
```

### Supported Audio Formats
- WAV, MP3, FLAC, OGG, and other formats supported by librosa

### Configuration Options

- `WHISPER_MODEL`: Whisper model size (default: "small")
- `ANALYZER_VRAM_GB`: VRAM limit for analyzer instances
- `MAX_CONCURRENCY`: Maximum concurrent job processing
- `POLL_INTERVAL`: Job queue polling interval in seconds
- `DEBUG`: Enable debug logging

## Key Algorithms

### Precise Segment Detection

The system uses a sophisticated dual-analysis approach:

1. **Tempo-Based Detection**
   - Calculates phrase length from detected tempo
   - Identifies peaks aligned to musical phrases
   - Uses tempo-adaptive minimum distance between peaks

2. **Moving Average Gap Detection**
   - Computes short (0.5s) and long (3.0s) moving averages of RMS energy
   - Detects divergence points where short MA exceeds long MA
   - Uses adaptive thresholding based on energy percentiles

3. **Multi-Level Peak Finding**
   - Primary peaks: High confidence, tempo-aligned
   - Secondary peaks: Lower threshold, half distance
   - High-energy peaks: Detected in high-energy regions

4. **Segment Fitting**
   - Fits detected segments to tempo points
   - Ensures boundaries align with musical structure

### Deep Segment Merging

Merges adjacent segments based on:
- Audio similarity (30% weight): RMS, spectral, MFCC, harmonic features
- Words-per-minute similarity (20% weight)
- Lyric gap analysis (15% weight)
- Duration similarity (15% weight)
- Relative energy assessment (10% weight)
- Relative duration assessment (10% weight)

Merges when confidence score ≥ 0.65

## Performance

- **VRAM Usage**: ~2GB per instance (configurable)
- **Processing Time**: Varies by audio length and model size
  - Small model: ~1-2x real-time
  - Medium model: ~0.5-1x real-time
  - Large model: ~0.25-0.5x real-time
- **Concurrency**: Supports multiple instances based on available VRAM

## Development

### Testing

Run tests with:
```bash
python test_analysis.py
```

### Adding New Features

- **New audio features**: Add to `analyze_segment_comprehensive()` in `frequencies.py`
- **New genres**: Update `GENRE_REF` in `style_inference.py`
- **New moods/themes**: Update `keywords.json`
- **New segmentation methods**: Extend `detect_music_segments_precise()` in `frequencies.py`

## License

[Add your license here]

## Contributing

[Add contribution guidelines here]

