#!/usr/bin/env python3
import sys
import os
import json
import traceback

current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.append(current_dir)

try:
    from Runpod_Analyzer.services.audio_analyzer import run_inference
except ImportError:
    runpod_dir = os.path.join(current_dir, "Runpod_Analyzer")
    if os.path.exists(runpod_dir) and runpod_dir not in sys.path:
        sys.path.append(runpod_dir)
    try:
        from services.audio_analyzer import run_inference
        print("Imported from services directly")
    except ImportError:
        print("Failed to import audio_analyzer. Checking paths...")
        print(sys.path)
        raise

def main():
    audio_filename = "We Rise Together.wav"
    audio_path = os.path.join(current_dir, audio_filename)
    
    if not os.path.exists(audio_path):
        print(f"Error: Audio file not found at {audio_path}")
        return

    work_dir = os.path.join(current_dir, "test_output_integrated")
    os.makedirs(work_dir, exist_ok=True)
    
    job = {
        "id": "test_integrated_002",
        "inputs": {
            "audio_path": audio_path,
            "create_plot": True,
            "return_visualization": True
        }
    }
    
    print("=" * 80)
    print("RUNNING IMPROVED SEGMENT DETECTION ANALYSIS")
    print("=" * 80)
    print(f"Audio file: {audio_path}")
    print(f"Output directory: {work_dir}")
    print("=" * 80)
    print()
    
    try:
        result = run_inference(job, work_dir=work_dir)
        
        output_json_path = os.path.join(work_dir, "result.json")
        with open(output_json_path, 'w') as f:
            json.dump(result, f, indent=2)
        
        print()
        print("=" * 80)
        print("ANALYSIS COMPLETE")
        print("=" * 80)
        print(f"JSON Output: {output_json_path}")
        
        if 'output' in result and 'track_summary' in result['output']:
            summary = result['output']['track_summary']
            print(f"\nResults:")
            print(f"  Total Segments: {summary.get('segments_count', 'N/A')}")
            print(f"  Duration: {summary.get('duration_seconds', 'N/A')} seconds")
            print(f"  Tempo: {summary.get('tempo_bpm', 'N/A')} BPM")
            
            if 'segment_analyses' in result['output']:
                segments = result['output']['segment_analyses']
                print(f"\nSegment Breakdown:")
                for seg in segments:
                    section_type = seg.get('section_type', 'unknown')
                    start = seg.get('start_sec', 0)
                    end = seg.get('end_sec', 0)
                    duration = end - start
                    print(f"  Segment {seg.get('segment_number', '?')}: {start:.2f}-{end:.2f}s ({duration:.2f}s) - {section_type}")
        
        plot_path = os.path.join(work_dir, "analysis_plot.png")
        if os.path.exists(plot_path):
            print(f"\nPlot saved to: {plot_path}")
        else:
            print("\nPlot was NOT generated/found.")
             
    except Exception as e:
        print(f"\nAnalysis failed: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    main()

