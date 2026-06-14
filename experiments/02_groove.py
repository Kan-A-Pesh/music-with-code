"""
Exp02 — Comparaison A/B de groove de batterie boom-bap (batterie SEULE).

But : isoler le GROOVE. On rend deux fois la MÊME structure rythmique (kick/snare/
hats, 8 mesures, 75 BPM), batterie seule, avec deux logiques de timing/vélocité :

  - renders/02_groove_new.wav : nouveau groove (knowledge/groove.py)
        swing marqué, snare laid-back, vélocités en motif, ghost notes, variations.
  - renders/02_groove_old.wav : ancien groove (logique copiée de exp01)
        swing faible uniforme, jitter gaussien indépendant, kick/snare pile.

Écouter en A/B : le NEW doit "groover" (tête qui hoche, feel relax derrière le
temps) là où le OLD sonne raide/mécanique.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))
import numpy as np
from song import Song, Track, Note, FX
from render import render_to_wav, render_song
from groove import GrooveConfig, boom_bap_pattern, KICK, SNARE, HAT

# --- réglages communs ---
TEMPO = 75
BARS = 8
BPBAR = 4.0


# ===========================================================================
# ANCIEN GROOVE — logique reprise telle quelle de experiments/01
# ===========================================================================
SWING_OLD = 0.12  # retard de la 2e croche (fraction de croche), exp01


def _humanize_old(start, vel, rng, t_jitter=0.012, v_jitter=0.08):
    """Humanisation exp01 : jitter gaussien indépendant timing + vélocité."""
    dt = rng.normal(0, t_jitter)
    dv = rng.normal(0, v_jitter)
    return max(0, start + dt), float(np.clip(vel + dv, 0.05, 1.0))


def _swung_old(eighth_index):
    """Position en beats d'une croche avec le swing faible de exp01."""
    base = eighth_index * 0.5
    if eighth_index % 2 == 1:
        base += SWING_OLD * 0.5
    return base


def build_old_drums() -> Track:
    """Reconstruit la piste batterie de exp01 (swing faible, jitter gaussien)."""
    rng = np.random.default_rng(42)
    drums = Track("drums_old", {"type": "drums"})
    for bar in range(BARS):
        b0 = bar * BPBAR
        for kpos in (0.0, 2.5):
            s, v = _humanize_old(b0 + kpos, 0.95, rng)
            drums.add(Note(KICK, s, 0.4, v))
        for spos in (1.0, 3.0):
            s, v = _humanize_old(b0 + spos, 0.85, rng)
            drums.add(Note(SNARE, s, 0.3, v))
        for e in range(8):
            s, v = _humanize_old(b0 + _swung_old(e), 0.5 if e % 2 == 0 else 0.32, rng)
            drums.add(Note(HAT, s, 0.12, v))
    drums.gain = 0.9
    return drums


# ===========================================================================
# NOUVEAU GROOVE — knowledge/groove.py
# ===========================================================================
def build_new_drums() -> Track:
    """Batterie boom-bap groovy via le module knowledge/groove.py."""
    rng = np.random.default_rng(42)
    cfg = GrooveConfig(
        swing_ratio=0.63,     # swing marqué sur les hats (~63 %)
        snare_delay_ms=24.0,  # caisse claire laid-back (+24 ms derrière)
        kick_delay_ms=-4.0,   # kick légèrement devant pour le punch
    )
    notes = boom_bap_pattern(BARS, rng, cfg, tempo=TEMPO, bpbar=BPBAR)
    drums = Track("drums_new", {"type": "drums"})
    drums.add(*notes)
    drums.gain = 0.9
    return drums


def make_song(track: Track, name: str) -> Song:
    """Morceau minimal : batterie seule + master FX lo-fi léger (comme exp01)."""
    song = Song(tempo=TEMPO, key="C", scale="major", name=name)
    song.tracks = [track]
    song.master_fx = [
        FX("saturate", {"drive": 1.4, "mix": 0.4}),
        FX("compressor", {"threshold_db": -16, "ratio": 2.5, "attack": 0.01,
                          "release": 0.12, "makeup_db": 3}),
        FX("eq", {"highpass": 35, "lowpass": 14000}),
    ]
    return song


def _peak_check(song: Song, label: str) -> float:
    """Rend en mémoire et renvoie le peak absolu (sanity : ni vide ni clippé)."""
    audio = render_song(song)
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    print(f"  {label:>8s} : peak={peak:.3f}  samples={audio.size}")
    return peak


if __name__ == "__main__":
    here = os.path.dirname(__file__)
    out_dir = os.path.join(here, "..", "renders")
    new_path = os.path.join(out_dir, "02_groove_new.wav")
    old_path = os.path.join(out_dir, "02_groove_old.wav")

    new_song = make_song(build_new_drums(), "groove_new")
    old_song = make_song(build_old_drums(), "groove_old")

    print("Sanity (peak doit être > 0 et idéalement < 1.0) :")
    new_peak = _peak_check(new_song, "new")
    old_peak = _peak_check(old_song, "old")

    render_to_wav(new_song, new_path)
    render_to_wav(old_song, old_path)

    print("\nWAV new :", os.path.relpath(new_path))
    print("WAV old :", os.path.relpath(old_path))
    if new_peak <= 0 or old_peak <= 0:
        print("ERREUR : un rendu est vide !")
    elif new_peak > 0.999 or old_peak > 0.999:
        print("ATTENTION : clipping possible (peak >= 1.0).")
    else:
        print("OK : les deux rendus sont non vides et non clippés.")
