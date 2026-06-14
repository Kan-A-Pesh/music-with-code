"""CLI : rend un song.json en WAV. Usage: python engine/render_json.py in.json out.wav"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
from song import Song
from render import render_to_wav

if __name__ == "__main__":
    song = Song.load(sys.argv[1])
    out = render_to_wav(song, sys.argv[2])
    dur = song.beats_to_sec(song.total_beats())
    print(f"OK {out} {dur:.1f}s {len(song.tracks)}tracks")
