"""
Exp01 — Tranche verticale lo-fi (8 mesures, 4 pistes).

But : prouver que le moteur (Song -> WAV) produit un morceau multipiste éditable
qui sonne décent. C'est la preuve de concept de toute la direction du projet.

Pistes :
  - drums   : boom-bap (kick/snare/hats) + swing + humanisation
  - bass    : fondamentale des accords, FM grave
  - chords  : e-piano FM, voicing lo-fi, progression Imaj7-vi7-ii7-V7
  - melody  : pentatonique mineure, phrasé clairsemé

Sortie : renders/01_lofi.wav  +  renders/01_lofi.song.json (éditable)
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
import theory
from song import Song, Track, Note, FX
from render import render_to_wav

rng = np.random.default_rng(42)  # humanisation déterministe

# --- réglages ---
TEMPO = 75
BARS = 8
BPBAR = 4.0
SWING = 0.12     # retard de la 2e croche (en fraction de croche)


def humanize(start, vel, t_jitter=0.012, v_jitter=0.08):
    """Décale légèrement le timing (en beats) et la vélocité, façon humain."""
    dt = rng.normal(0, t_jitter)
    dv = rng.normal(0, v_jitter)
    return max(0, start + dt), float(np.clip(vel + dv, 0.05, 1.0))


def swung(eighth_index):
    """Position en beats d'une croche (index 0..) avec swing."""
    base = eighth_index * 0.5
    if eighth_index % 2 == 1:  # croches faibles retardées
        base += SWING * 0.5
    return base


song = Song(tempo=TEMPO, key="C", scale="major", name="lofi_slice")

# Progression lo-fi : Imaj7 - vi7 - ii7 - V7  (Cmaj7 - Am7 - Dm7 - G7)
prog_romans = ["I", "vi", "ii", "V"]
# accords diatoniques 7e, en Do (C4=60). On baisse d'une octave pour le voicing.
chords_per_bar = theory.progression(60, prog_romans, key="major", sevenths=True)

# =============================== DRUMS ===============================
drums = Track("drums", {"type": "drums"})
for bar in range(BARS):
    b0 = bar * BPBAR
    # Kick : temps 1, et "et" du temps 3 (boom-bap)
    for kpos in [0.0, 2.5]:
        s, v = humanize(b0 + kpos, 0.95)
        drums.add(Note(36, s, 0.4, v))
    # Snare : temps 2 et 4
    for spos in [1.0, 3.0]:
        s, v = humanize(b0 + spos, 0.85)
        drums.add(Note(38, s, 0.3, v))
    # Hi-hats : croches swinguées, vélocité alternée
    for e in range(8):
        s, v = humanize(b0 + swung(e), 0.5 if e % 2 == 0 else 0.32)
        drums.add(Note(42, s, 0.12, v))
drums.gain = 0.9

# =============================== BASS ===============================
bass = Track("bass", {"type": "fm", "ratio": 1.0, "index": 1.2, "index_decay": 1.0,
                      "a": 0.005, "d": 0.25, "s": 0.6, "r": 0.15, "amp": 0.9})
for bar in range(BARS):
    b0 = bar * BPBAR
    root = chords_per_bar[bar % 4][0] - 24  # 2 octaves sous le voicing d'accord
    # fondamentale temps 1 (longue) + rebond octave/quinte temps 3
    s, v = humanize(b0, 0.9); bass.add(Note(root, s, 1.6, v))
    s, v = humanize(b0 + 2.5, 0.7); bass.add(Note(root + 7, s, 0.6, v))
bass.gain = 0.85
bass.fx = [FX("lowpass" if False else "eq", {"lowpass": 2500})]

# =============================== CHORDS (e-piano FM) ===============================
chords = Track("chords", {"type": "fm", "ratio": 2.0, "index": 2.2, "index_decay": 2.5,
                          "a": 0.01, "d": 0.6, "s": 0.5, "r": 0.5, "amp": 0.4})
for bar in range(BARS):
    b0 = bar * BPBAR
    voicing = chords_per_bar[bar % 4]
    # joue l'accord temps 1 (tenue) + petite reprise temps 3 (lo-fi "pump")
    for hit, dur in [(0.0, 2.2), (2.5, 1.2)]:
        for n in voicing:
            s, v = humanize(b0 + hit, 0.55, t_jitter=0.02)
            chords.add(Note(n, s, dur, v))
chords.gain = 0.7
chords.fx = [FX("eq", {"highpass": 180}),
             FX("reverb", {"decay": 1.4, "mix": 0.22, "damp": 4500})]

# =============================== MELODY ===============================
melody = Track("melody", {"type": "synth", "wave": "triangle", "cutoff": 2600, "q": 0.7,
                          "a": 0.01, "d": 0.2, "s": 0.5, "r": 0.25, "amp": 0.5})
penta = theory.scale(72, "major_pentatonic", octaves=1)  # C5 penta majeur
# phrase clairsemée : quelques notes par 2 mesures, laisse respirer
motif_positions = [0.0, 1.5, 2.0, 3.5, 4.0, 6.0, 6.5, 7.0]  # beats dans un bloc de 8
for block in range(BARS // 2):
    base = block * 8
    notes = rng.choice(penta, size=len(motif_positions))
    for pos, pitch in zip(motif_positions, notes):
        if rng.random() < 0.75:  # parfois on saute une note (respiration)
            s, v = humanize(base + pos, 0.6, t_jitter=0.015)
            melody.add(Note(int(pitch), s, 0.45, v))
melody.gain = 0.6
melody.fx = [FX("delay", {"time_beats": 0.75, "feedback": 0.3, "mix": 0.2}),
             FX("reverb", {"decay": 1.6, "mix": 0.2, "damp": 5000})]

# =============================== ASSEMBLE ===============================
song.tracks = [drums, bass, chords, melody]
song.master_fx = [
    FX("saturate", {"drive": 1.4, "mix": 0.4}),   # chaleur
    FX("bitcrush", {"bits": 12, "downsample": 1}),  # grain lo-fi léger
    FX("compressor", {"threshold_db": -16, "ratio": 2.5, "attack": 0.01,
                      "release": 0.12, "makeup_db": 3}),
    FX("eq", {"highpass": 35, "lowpass": 14000}),
]

if __name__ == "__main__":
    here = os.path.dirname(__file__)
    json_path = os.path.join(here, "..", "renders", "01_lofi.song.json")
    wav_path = os.path.join(here, "..", "renders", "01_lofi.wav")
    song.save(json_path)
    render_to_wav(song, wav_path)
    print("song JSON :", os.path.relpath(json_path))
    print("WAV       :", os.path.relpath(wav_path))
    print("tracks    :", [t.name for t in song.tracks])
    print("total beats:", song.total_beats(), "= ", song.beats_to_sec(song.total_beats()), "s")
