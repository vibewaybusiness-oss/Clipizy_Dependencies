import os
import sys
import json
import traceback

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(SCRIPT_DIR)
SERVICES_DIR = os.path.join(SCRIPT_DIR, "services")

if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
if SERVICES_DIR not in sys.path:
    sys.path.insert(0, SERVICES_DIR)

try:
    from services.audio_analyzer import run_inference
except ImportError as e:
    print(f"Failed to import: {e}")
    sys.exit(1)

print("=" * 80)
print("RUNNING IMPROVED SEGMENT DETECTION TEST")
print("=" * 80)

audio_filename = "We Rise Together.wav"
audio_path = os.path.join(PARENT_DIR, audio_filename)

if not os.path.exists(audio_path):
    print(f"❌ Audio file not found at: {audio_path}")
    print(f"   Current directory: {os.getcwd()}")
    print(f"   Script directory: {SCRIPT_DIR}")
    print(f"   Parent directory: {PARENT_DIR}")
    sys.exit(1)

print(f"✅ Found audio file: {audio_path}")

work_dir = os.path.join(PARENT_DIR, "test_output_integrated")
os.makedirs(work_dir, exist_ok=True)

job = {
    "id": "test_improved_001",
    "inputs": {
        "audio_path": audio_path,
        "create_plot": True,
        "return_visualization": True
    }
}

print(f"\n📁 Output directory: {work_dir}")
print("⏳ Starting analysis (this may take a few minutes)...")
print("=" * 80)

try:
    result = run_inference(job, work_dir=work_dir)
    
    output_json_path = os.path.join(work_dir, "result.json")
    with open(output_json_path, 'w') as f:
        json.dump(result, f, indent=2)
    
    print("\n" + "=" * 80)
    print("✅ ANALYSIS COMPLETE")
    print("=" * 80)
    print(f"📄 JSON Output: {output_json_path}")
    
    if 'output' in result and 'track_summary' in result['output']:
        summary = result['output']['track_summary']
        print(f"\n📊 Results Summary:")
        print(f"   Total Segments: {summary.get('segments_count', 'N/A')}")
        print(f"   Duration: {summary.get('duration_seconds', 'N/A')} seconds")
        print(f"   Tempo: {summary.get('tempo_bpm', 'N/A')} BPM")
        
        if 'segment_analyses' in result['output']:
            segments = result['output']['segment_analyses']
            print(f"\n📋 Segment Breakdown:")
            for seg in segments:
                section_type = seg.get('section_type', 'unknown')
                start = seg.get('start_sec', 0)
                end = seg.get('end_sec', 0)
                duration = end - start
                energy = seg.get('music_features', {}).get('energy_level', 'unknown')
                print(f"   Segment {seg.get('segment_number', '?'):2d}: {start:6.2f}-{end:6.2f}s ({duration:5.2f}s) - {section_type:12s} [{energy}]")
    
    plot_path = os.path.join(work_dir, "analysis_plot.png")
    if os.path.exists(plot_path):
        print(f"\n📈 Plot saved to: {plot_path}")
    else:
        print("\n⚠️  Plot was NOT generated/found.")
    
    print("\n" + "=" * 80)
    print("✅ TEST COMPLETED SUCCESSFULLY")
    print("=" * 80)
             
except Exception as e:
    print(f"\n❌ Analysis failed: {e}")
    traceback.print_exc()
    sys.exit(1)

