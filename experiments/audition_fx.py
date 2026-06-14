"""
audition_fx.py — Banc d'audition des FX (surtout les nouveaux de mouvement).

Un même motif (accord rhodes + petit lead) joué : DRY, puis avec chaque FX, pour
entendre la dimension ajoutée. Séquence étiquetée.

Sortie : renders/audition_fx.wav + index console.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
import synth
from song import Song, Track, Note, FX
from render import render_song
import presets

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)


def motif(start):
    """Accord rhodes tenu + arpège court, ~4 beats."""
    ev = []
    for p in [60, 64, 67, 71]:          # Cmaj7
        ev.append(Note(p, start, 3.5, 0.6))
    for i, p in enumerate([72, 71, 67, 64]):
        ev.append(Note(p, start + i * 0.5, 0.45, 0.55))
    return ev, start + 5


CASES = [
    ("dry", None),
    ("reverb_hall", FX("reverb", {"decay": 2.8, "mix": 0.4, "damp": 4500})),
    ("chorus", FX("chorus", {"rate": 0.8, "depth": 14, "mix": 0.5, "voices": 3})),
    ("phaser", FX("phaser", {"rate": 0.4, "depth": 0.7, "stages": 6, "mix": 0.6})),
    ("flanger", FX("flanger", {"rate": 0.25, "depth": 3.5, "feedback": 0.55, "mix": 0.5})),
    ("tremolo", FX("tremolo", {"rate": 5.0, "depth": 0.6})),
    ("autopan", FX("autopan", {"rate": 0.7, "depth": 0.85})),
    ("delay_pingpong", FX("delay", {"time_beats": 0.5, "feedback": 0.4, "mix": 0.35, "pingpong": True})),
    ("chorus+reverb", [FX("chorus", {"rate": 0.7, "depth": 12, "mix": 0.4}),
                       FX("reverb", {"decay": 2.2, "mix": 0.3})]),
]

if __name__ == "__main__":
    try:
        rhodes = presets.get_preset("rhodes")
    except KeyError:
        rhodes = {"type": "fm", "ratio": 2.0, "index": 2.0, "index_decay": 2.5,
                  "a": 0.005, "d": 0.6, "s": 0.4, "r": 0.5, "amp": 0.5}
    s = Song(tempo=90, name="audition_fx")
    s.automaster = False
    cursor = 0.0
    print("Banc FX (rhodes Cmaj7 + arpège) :")
    for label, fx in CASES:
        ev, nxt = motif(cursor)
        t = Track(label, dict(rhodes))
        t.events = ev
        if fx:
            t.fx = fx if isinstance(fx, list) else [fx]
        s.tracks.append(t)
        print(f"  {cursor*60/90:6.1f}s  {label}")
        cursor = nxt
    audio = render_song(s)
    synth.write_wav(R("audition_fx.wav"), audio, autonorm=True)
    print("\nWAV: renders/audition_fx.wav")
