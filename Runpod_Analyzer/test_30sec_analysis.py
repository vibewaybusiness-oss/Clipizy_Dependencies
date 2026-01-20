#!/usr/bin/env python3
"""
Test audio analyzer with test30sec.mp3 file
Validates the output format and structure
"""

import os
import sys
import json
import unittest
from typing import Dict, Any

# Add services directory to path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICES_DIR = os.path.join(SCRIPT_DIR, "services")

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
if SERVICES_DIR not in sys.path:
    sys.path.insert(0, SERVICES_DIR)

from services.audio_analyzer import run_inference


class Test30SecAnalysis(unittest.TestCase):
    """Test audio analysis with test30sec.mp3"""
    
    @classmethod
    def setUpClass(cls):
        """Set up test file path"""
        cls.test_file = os.path.join(SCRIPT_DIR, "test30sec.mp3")
        cls.has_test_file = os.path.exists(cls.test_file)
        
        if not cls.has_test_file:
            print(f"⚠️  Warning: Test file not found: {cls.test_file}")
            print("   Some tests will be skipped")
    
    @unittest.skipUnless(
        os.path.exists(os.path.join(SCRIPT_DIR, "test30sec.mp3")),
        "test30sec.mp3 file not found"
    )
    def test_file_exists(self):
        """Verify test file exists"""
        test_file_path = os.path.join(SCRIPT_DIR, "test30sec.mp3")
        self.assertTrue(
            os.path.exists(test_file_path),
            f"Test file not found: {test_file_path}"
        )
    
    @unittest.skipUnless(
        os.path.exists(os.path.join(SCRIPT_DIR, "test30sec.mp3")),
        "test30sec.mp3 file not found"
    )
    def test_analyze_audio_file(self):
        """Test analyzing the 30-second audio file"""
        print(f"\n{'='*80}")
        print("Testing Audio Analysis with test30sec.mp3")
        print(f"{'='*80}")
        
        test_job = {
            "id": "test-30sec-001",
            "name": "audio_analyzer",
            "inputs": {
                "audio_path": self.test_file
            }
        }
        
        print(f"\n📁 Audio file: {self.test_file}")
        print(f"📋 Job ID: {test_job['id']}")
        
        # Run analysis
        print("\n🔄 Running audio analysis...")
        result = run_inference(test_job)
        
        # Verify top-level structure
        self.assertIn('status', result, "Result should have 'status' field")
        self.assertEqual(result['status'], 'success', "Status should be 'success'")
        self.assertIn('output', result, "Result should have 'output' field")
        self.assertIn('job_dir', result, "Result should have 'job_dir' field")
        
        output = result['output']
        
        print(f"\n✅ Analysis completed successfully!")
        print(f"📊 Status: {result['status']}")
        print(f"📁 Job directory: {result.get('job_dir', 'N/A')}")
        
        # Validate output structure
        self._validate_output_structure(output)
        
        # Print summary
        self._print_analysis_summary(output)
        
        # Save result to file for inspection
        output_file = os.path.join(SCRIPT_DIR, "test_30sec_result.json")
        with open(output_file, 'w') as f:
            json.dump(result, f, indent=2)
        print(f"\n💾 Full results saved to: {output_file}")
        
        return result
    
    def _validate_output_structure(self, output: Dict[str, Any]):
        """Validate the output structure matches expected format"""
        print(f"\n{'='*80}")
        print("Validating Output Structure")
        print(f"{'='*80}")
        
        # Check required top-level keys
        required_keys = ['track_summary', 'lyrics', 'semantic_analysis', 'segment_analyses', 'metadata']
        for key in required_keys:
            self.assertIn(key, output, f"Output should have '{key}' field")
            print(f"✅ Found '{key}' field")
        
        # Validate track_summary
        self._validate_track_summary(output['track_summary'])
        
        # Validate lyrics
        self._validate_lyrics(output['lyrics'])
        
        # Validate semantic_analysis
        self._validate_semantic_analysis(output['semantic_analysis'])
        
        # Validate segment_analyses
        self._validate_segment_analyses(output['segment_analyses'])
        
        # Validate metadata
        self._validate_metadata(output['metadata'])
        
        print(f"\n✅ All structure validations passed!")
    
    def _validate_track_summary(self, summary: Dict[str, Any]):
        """Validate track_summary structure"""
        required_fields = [
            'duration_seconds', 'tempo_bpm', 'time_signature',
            'segments_count', 'lyrics_segments_count', 'short_text_summary',
            'segments_timing'
        ]
        
        for field in required_fields:
            self.assertIn(field, summary, f"track_summary should have '{field}'")
        
        # Validate types
        self.assertIsInstance(summary['duration_seconds'], (int, float))
        self.assertIsInstance(summary['tempo_bpm'], (int, float))
        self.assertIsInstance(summary['time_signature'], str)
        self.assertIsInstance(summary['segments_count'], int)
        self.assertIsInstance(summary['lyrics_segments_count'], int)
        self.assertIsInstance(summary['short_text_summary'], str)
        self.assertIsInstance(summary['segments_timing'], dict)
        
        # Validate segments_timing structure
        for seg_num, timing in summary['segments_timing'].items():
            self.assertIn('start_sec', timing)
            self.assertIn('end_sec', timing)
            self.assertIn('duration', timing)
            self.assertIn('energy', timing)
            self.assertIn('section_type', timing)
            
            self.assertIn('rms_mean', timing['energy'])
            self.assertIn('level', timing['energy'])
            self.assertIn(timing['energy']['level'], ['low', 'medium', 'high'])
            self.assertIn(timing['section_type'], ['intro', 'verse', 'outro'])
    
    def _validate_lyrics(self, lyrics: list):
        """Validate lyrics structure"""
        self.assertIsInstance(lyrics, list, "lyrics should be a list")
        
        for lyric in lyrics:
            self.assertIn('start_sec', lyric)
            self.assertIn('end_sec', lyric)
            self.assertIn('text', lyric)
            
            self.assertIsInstance(lyric['start_sec'], (int, float))
            self.assertIsInstance(lyric['end_sec'], (int, float))
            self.assertIsInstance(lyric['text'], str)
            
            # Validate timing
            self.assertLessEqual(lyric['start_sec'], lyric['end_sec'])
    
    def _validate_semantic_analysis(self, semantic: Dict[str, Any]):
        """Validate semantic_analysis structure"""
        required_fields = ['primary_genre', 'mood', 'themes', 'narrative_pov']
        
        for field in required_fields:
            self.assertIn(field, semantic, f"semantic_analysis should have '{field}'")
        
        # Validate types
        self.assertIsInstance(semantic['primary_genre'], str)
        self.assertIsInstance(semantic['mood'], list)
        self.assertIsInstance(semantic['themes'], list)
        self.assertIsInstance(semantic['narrative_pov'], str)
        
        # Validate narrative_pov values
        valid_pov = ['first person', 'second person', 'third person', 'mixed']
        self.assertIn(semantic['narrative_pov'], valid_pov)
        
        # Validate genre values (output uses spaces, not underscores - see merge_analysis.py line 115)
        # The genre is converted from "hip_hop_rap" to "hip hop rap" in the output
        valid_genres_with_spaces = ['hip hop rap', 'pop', 'rock', 'edm dance', 'rb soul', 'spoken word']
        valid_genres_with_underscores = ['hip_hop_rap', 'pop', 'rock', 'edm_dance', 'rb_soul', 'spoken_word']
        
        # Normalize both the output and valid genres for comparison
        genre_normalized = semantic['primary_genre'].lower().replace('_', ' ')
        valid_genres_normalized = [g.lower().replace('_', ' ') for g in valid_genres_with_underscores]
        
        self.assertIn(genre_normalized, valid_genres_normalized,
                     f"Genre '{semantic['primary_genre']}' (normalized: '{genre_normalized}') not in valid genres: {valid_genres_normalized}")
    
    def _validate_segment_analyses(self, segments: list):
        """Validate segment_analyses structure"""
        self.assertIsInstance(segments, list, "segment_analyses should be a list")
        self.assertGreater(len(segments), 0, "Should have at least one segment")
        
        for segment in segments:
            required_fields = [
                'segment_number', 'start_sec', 'end_sec', 'lyrics',
                'section_type', 'music_features', 'rms_mean'
            ]
            
            for field in required_fields:
                self.assertIn(field, segment, f"segment should have '{field}'")
            
            # Validate types
            self.assertIsInstance(segment['segment_number'], int)
            self.assertIsInstance(segment['start_sec'], (int, float))
            self.assertIsInstance(segment['end_sec'], (int, float))
            self.assertIsInstance(segment['lyrics'], str)
            self.assertIsInstance(segment['section_type'], str)
            self.assertIsInstance(segment['music_features'], dict)
            self.assertIsInstance(segment['rms_mean'], (int, float))
            
            # Validate section_type
            self.assertIn(segment['section_type'], ['intro', 'verse', 'outro'])
            
            # Validate music_features
            mf = segment['music_features']
            required_mf = ['tempo_bpm', 'energy_level', 'spectral_brightness', 'key', 'beat_count', 'character']
            for field in required_mf:
                self.assertIn(field, mf, f"music_features should have '{field}'")
            
            # Validate energy_level
            self.assertIn(mf['energy_level'], ['low', 'medium', 'high'])
            
            # Validate spectral_brightness
            self.assertIn(mf['spectral_brightness'], ['bright', 'neutral', 'dark'])
            
            # Validate character
            self.assertIn(mf['character'], ['harmonic_dominant', 'percussive_dominant'])
    
    def _validate_metadata(self, metadata: Dict[str, Any]):
        """Validate metadata structure"""
        required_fields = ['analysis_id', 'timestamp', 'audio_duration', 'total_segments']
        
        for field in required_fields:
            self.assertIn(field, metadata, f"metadata should have '{field}'")
        
        # Validate types
        self.assertIsInstance(metadata['analysis_id'], str)
        self.assertIsInstance(metadata['timestamp'], str)
        self.assertIsInstance(metadata['audio_duration'], (int, float))
        self.assertIsInstance(metadata['total_segments'], int)
    
    def _print_analysis_summary(self, output: Dict[str, Any]):
        """Print a human-readable summary of the analysis"""
        print(f"\n{'='*80}")
        print("Analysis Summary")
        print(f"{'='*80}")
        
        summary = output['track_summary']
        semantic = output['semantic_analysis']
        segments = output['segment_analyses']
        metadata = output['metadata']
        
        print(f"\n📊 Track Summary:")
        print(f"   Duration: {summary['duration_seconds']:.2f} seconds")
        print(f"   Tempo: {summary['tempo_bpm']:.1f} BPM")
        print(f"   Time Signature: {summary['time_signature']}")
        print(f"   Segments: {summary['segments_count']}")
        print(f"   Lyrics Words: {summary['lyrics_segments_count']}")
        print(f"   Genre: {summary['short_text_summary']}")
        
        print(f"\n🎵 Semantic Analysis:")
        print(f"   Primary Genre: {semantic['primary_genre']}")
        print(f"   Mood: {', '.join(semantic['mood'])}")
        print(f"   Themes: {', '.join(semantic['themes']) if semantic['themes'] else 'None detected'}")
        print(f"   Narrative POV: {semantic['narrative_pov']}")
        
        print(f"\n🎼 Segments ({len(segments)} total):")
        for seg in segments[:5]:  # Show first 5 segments
            mf = seg['music_features']
            print(f"   Segment {seg['segment_number']}:")
            print(f"      Time: {seg['start_sec']:.2f}s - {seg['end_sec']:.2f}s")
            print(f"      Type: {seg['section_type']}")
            print(f"      Tempo: {mf['tempo_bpm']:.1f} BPM")
            print(f"      Energy: {mf['energy_level']}")
            print(f"      Key: {mf['key']}")
            print(f"      Lyrics: {seg['lyrics'][:50]}..." if len(seg['lyrics']) > 50 else f"      Lyrics: {seg['lyrics']}")
        
        if len(segments) > 5:
            print(f"   ... and {len(segments) - 5} more segments")
        
        print(f"\n📝 Lyrics:")
        lyrics = output['lyrics']
        print(f"   Total words: {len(lyrics)}")
        if lyrics:
            print(f"   First few words: {' '.join([l['text'] for l in lyrics[:10]])}...")
        
        print(f"\n🔖 Metadata:")
        print(f"   Analysis ID: {metadata['analysis_id']}")
        print(f"   Timestamp: {metadata['timestamp']}")
        print(f"   Audio Duration: {metadata['audio_duration']:.2f}s")
        print(f"   Total Segments: {metadata['total_segments']}")


if __name__ == "__main__":
    print("=" * 80)
    print("Audio Analyzer Test - test30sec.mp3")
    print("=" * 80)
    
    # Run tests
    unittest.main(verbosity=2)

