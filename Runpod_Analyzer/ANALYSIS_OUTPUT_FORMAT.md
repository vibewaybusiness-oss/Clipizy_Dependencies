# Audio Analysis Output Format

This document describes the complete structure and format of data returned by the audio analyzer service.

## Top-Level Response Structure

The analyzer returns a dictionary with the following structure:

```json
{
  "status": "success",
  "output": { ... },  // Main analysis results (see below)
  "job_dir": "/tmp/jobs/job_id"  // Temporary directory path
}
```

## Main Output Structure (`output` field)

The `output` field contains all analysis results organized into the following sections:

### 1. Track Summary (`track_summary`)

High-level overview of the entire track:

```json
{
  "track_summary": {
    "duration_seconds": 180.5,           // Total track duration in seconds (float, rounded to 2 decimals)
    "tempo_bpm": 120.0,                  // Overall tempo in beats per minute (float, rounded to 1 decimal)
    "time_signature": "4/4",             // Time signature (string, e.g., "4/4", "3/4", "6/8")
    "segments_count": 8,                 // Number of musical segments detected (integer)
    "lyrics_segments_count": 150,        // Number of lyric word segments (integer)
    "short_text_summary": "Pop",         // Primary genre as display text (string, title case)
    "segments_timing": {                 // Timing information for each segment
      "1": {
        "start_sec": 0.0,                // Segment start time in seconds (float, rounded to 2 decimals)
        "end_sec": 22.5,                 // Segment end time in seconds (float, rounded to 2 decimals)
        "duration": 22.5,                // Segment duration in seconds (float, rounded to 2 decimals)
        "energy": {
          "rms_mean": 0.125,             // Root mean square energy (float, rounded to 3 decimals)
          "level": "medium"              // Energy level: "low", "medium", or "high" (string)
        },
        "section_type": "intro"          // Section type: "intro", "verse", or "outro" (string)
      },
      "2": { ... },
      ...
    }
  }
}
```

### 2. Lyrics (`lyrics`)

Word-level transcription with timestamps:

```json
{
  "lyrics": [
    {
      "start_sec": 0.5,                  // Word start time in seconds (float)
      "end_sec": 0.8,                    // Word end time in seconds (float)
      "text": "Hello"                    // Word text (string)
    },
    {
      "start_sec": 0.8,
      "end_sec": 1.2,
      "text": "world"
    },
    ...
  ]
}
```

**Note:** Lyrics are filtered to remove noise segments (minimum 0.5 seconds duration).

### 3. Semantic Analysis (`semantic_analysis`)

Text-based analysis of lyrics:

```json
{
  "semantic_analysis": {
    "primary_genre": "pop",              // Primary genre (string, lowercase with underscores)
                                         // Possible values: "hip_hop_rap", "pop", "rock", 
                                         // "edm_dance", "rb_soul", "spoken_word"
    "mood": [                            // Detected moods (array of strings, top 3)
      "energetic",
      "upbeat",
      "happy"
    ],
    "themes": [                          // Detected themes (array of strings, top 5)
      "love",
      "celebration",
      "freedom"
    ],
    "narrative_pov": "first person"      // Narrative point of view (string)
                                         // Possible values: "first person", "second person", 
                                         // "third person", "mixed"
  }
}
```

### 4. Segment Analyses (`segment_analyses`)

Detailed analysis for each musical segment:

```json
{
  "segment_analyses": [
    {
      "segment_number": 1,               // Segment number (integer, 1-indexed)
      "start_sec": 0.0,                  // Segment start time (float, rounded to 2 decimals)
      "end_sec": 22.5,                   // Segment end time (float, rounded to 2 decimals)
      "lyrics": "Hello world this is...", // Combined lyrics text for this segment (string)
      "section_type": "intro",           // Section type: "intro", "verse", or "outro" (string)
      "music_features": {
        "tempo_bpm": 120.0,              // Segment tempo (float, rounded to 1 decimal)
        "energy_level": "medium",        // Energy level: "low", "medium", or "high" (string)
        "spectral_brightness": "neutral", // Spectral brightness: "bright", "neutral", or "dark" (string)
        "key": "C",                      // Musical key (string, e.g., "C", "D", "F#")
        "beat_count": 45,                // Number of beats in segment (integer)
        "character": "harmonic_dominant"  // Character: "harmonic_dominant" or "percussive_dominant" (string)
      },
      "rms_mean": 0.125                  // Root mean square energy mean (float)
    },
    {
      "segment_number": 2,
      ...
    },
    ...
  ]
}
```

### 5. Metadata (`metadata`)

Analysis metadata:

```json
{
  "metadata": {
    "analysis_id": "550e8400-e29b-41d4-a716-446655440000",  // Unique analysis ID (UUID string)
    "timestamp": "2024-01-15T10:30:45.123456",              // ISO format timestamp (string)
    "audio_duration": 180.5,                                // Total audio duration (float)
    "total_segments": 8                                     // Total number of segments (integer)
  }
}
```

## Complete Example Output

```json
{
  "status": "success",
  "output": {
    "track_summary": {
      "duration_seconds": 180.5,
      "tempo_bpm": 120.0,
      "time_signature": "4/4",
      "segments_count": 8,
      "lyrics_segments_count": 150,
      "short_text_summary": "Pop",
      "segments_timing": {
        "1": {
          "start_sec": 0.0,
          "end_sec": 22.5,
          "duration": 22.5,
          "energy": {
            "rms_mean": 0.125,
            "level": "medium"
          },
          "section_type": "intro"
        }
      }
    },
    "lyrics": [
      {
        "start_sec": 0.5,
        "end_sec": 0.8,
        "text": "Hello"
      }
    ],
    "semantic_analysis": {
      "primary_genre": "pop",
      "mood": ["energetic", "upbeat", "happy"],
      "themes": ["love", "celebration"],
      "narrative_pov": "first person"
    },
    "segment_analyses": [
      {
        "segment_number": 1,
        "start_sec": 0.0,
        "end_sec": 22.5,
        "lyrics": "Hello world...",
        "section_type": "intro",
        "music_features": {
          "tempo_bpm": 120.0,
          "energy_level": "medium",
          "spectral_brightness": "neutral",
          "key": "C",
          "beat_count": 45,
          "character": "harmonic_dominant"
        },
        "rms_mean": 0.125
      }
    ],
    "metadata": {
      "analysis_id": "550e8400-e29b-41d4-a716-446655440000",
      "timestamp": "2024-01-15T10:30:45.123456",
      "audio_duration": 180.5,
      "total_segments": 8
    }
  },
  "job_dir": "/tmp/jobs/job_12345"
}
```

## Data Types and Ranges

### Numeric Values
- **Duration/Timing**: Float values in seconds, rounded to 2 decimal places
- **Tempo**: Float values in BPM, rounded to 1 decimal place
- **RMS Energy**: Float values typically between 0.0 and 1.0, rounded to 3 decimal places
- **Beat Count**: Integer values

### String Enumerations

**Energy Levels:**
- `"low"` - RMS mean < 0.1
- `"medium"` - RMS mean between 0.1 and 0.15
- `"high"` - RMS mean >= 0.15

**Section Types:**
- `"intro"` - First segment
- `"verse"` - Middle segments
- `"outro"` - Last segment

**Spectral Brightness:**
- `"bright"` - High spectral centroid (top 33%)
- `"neutral"` - Medium spectral centroid (middle 33%)
- `"dark"` - Low spectral centroid (bottom 33%)

**Musical Keys:**
- Standard musical keys: `"C"`, `"C#"`, `"D"`, `"D#"`, `"E"`, `"F"`, `"F#"`, `"G"`, `"G#"`, `"A"`, `"A#"`, `"B"`

**Genres:**
- `"hip_hop_rap"`
- `"pop"`
- `"rock"`
- `"edm_dance"`
- `"rb_soul"`
- `"spoken_word"`

**Narrative POV:**
- `"first person"`
- `"second person"`
- `"third person"`
- `"mixed"`

## Processing Notes

1. **Segment Merging**: Similar segments are merged if similarity score >= 0.65 (based on audio features, lyrics, and duration)

2. **Lyrics Filtering**: Word segments with duration < 0.5 seconds are filtered out as noise

3. **Time Alignment**: Musical segments are aligned to lyric timestamps within 2 seconds tolerance

4. **Energy Classification**: Based on RMS (Root Mean Square) values:
   - Low: < 0.1
   - Medium: 0.1 - 0.15
   - High: >= 0.15

5. **Genre Inference**: Based on keyword matching, tempo range, and words-per-second rate

6. **Mood/Theme Extraction**: Uses keyword matching from `keywords.json` file, returns top matches

