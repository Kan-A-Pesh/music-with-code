"""
Exp13 — Le morceau « vivant » : synthèse de tout le projet.

On reprend le lo-fi initial (exp01) et on applique TOUT ce qu'on a validé :
  - voice leading des accords (knowledge/voicing.py) — fini l'empilement brut
  - notes étrangères expressives dans la mélodie (melody.add_expressive_tones) :
    appoggiature au climax + passing + neighbor → la ligne « chante »
  - humanisation rythmique corrélée (rhythm.humanize : jitter borné + vélocités
    en motif) sur la batterie et les accords
  - groove swingué cohérent

A/B/C :
  A = le tout premier lo-fi (exp01, mélodie random, accords empilés) — le "départ"
  B = version vivante (voice leading + notes étrangères + humanisation)
  C = comme B mais notes étrangères poussées (plus d'appoggiatures/passing)

Sortie : renders/13_lofi_A_v1.wav, _B_vivant.wav, _C_pousse.wav + _B.song.json
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))
import numpy as np
import theory
from song import Song, Track, Note, FX
from render import render_to_wav
import voicing as vo
import melody as mel
import rhythm as rh

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)

TEMPO = 75
BARS = 8
BPBAR = 4.0
ROOT = 60
SCALE = theory.SCALES["major"]

# Progression lo-fi validée : Imaj7 - vi7 - ii7 - V7
base_prog = theory.progression(ROOT, ["I", "vi", "ii", "V"], key="major", sevenths=True)
prog_bars = [base_prog[b % 4] for b in range(BARS)]

EPIANO = {"type": "fm", "ratio": 2.0, "index": 2.2, "index_decay": 2.5,
          "a": 0.01, "d": 0.6, "s": 0.5, "r": 0.5, "amp": 0.4}
BASS = {"type": "fm", "ratio": 1.0, "index": 1.2, "index_decay": 1.0,
        "a": 0.005, "d": 0.25, "s": 0.6, "r": 0.15, "amp": 0.9}
MEL = {"type": "synth", "wave": "triangle", "cutoff": 2600, "q": 0.7,
       "a": 0.01, "d": 0.2, "s": 0.5, "r": 0.25, "amp": 0.5}
MASTER = [FX("saturate", {"drive": 1.4, "mix": 0.4}), FX("bitcrush", {"bits": 12}),
          FX("compressor", {"threshold_db": -16, "ratio": 2.5, "attack": 0.01,
                            "release": 0.12, "makeup_db": 3}),
          FX("eq", {"highpass": 35, "lowpass": 14000})]


# ===========================================================================
# DRUMS (groove humanisé)
# ===========================================================================
def build_drums(rng, humanized=True):
    t = Track("drums", {"type": "drums"}); t.gain = 0.9
    raw = []
    for bar in range(BARS):
        b0 = bar * BPBAR
        for kp in [0.0, 2.5]:
            raw.append(Note(36, b0 + kp, 0.4, 0.95))
        for sp in [1.0, 3.0]:
            raw.append(Note(38, b0 + sp, 0.3, 0.85))
        for e in range(8):
            pos = e * 0.5 + (0.06 if e % 2 else 0)  # swing
            raw.append(Note(42, b0 + pos, 0.12, 0.5 if e % 2 == 0 else 0.32))
    if humanized:
        raw = rh.humanize(raw, timing_ms=7, tempo=TEMPO, rng=rng)
    t.events = raw
    return t


# ===========================================================================
# CHORDS (voice-leadé + léger strum/humanisation)
# ===========================================================================
def build_chords(rng, voice_led=True):
    t = Track("chords", dict(EPIANO)); t.gain = 0.7
    t.fx = [FX("eq", {"highpass": 180}),
            FX("reverb", {"decay": 1.4, "mix": 0.22, "damp": 4500})]
    if voice_led:
        v0 = vo.initial_voicing(prog_bars[0], center=64)
        voicings = vo.lead_voicings(prog_bars, v0)
    else:
        voicings = [sorted(c) for c in prog_bars]   # empilé brut (comme v1)
    raw = []
    for bar in range(BARS):
        b0 = bar * BPBAR
        voic = voicings[bar]
        for hit, dur in [(0.0, 2.2), (2.5, 1.2)]:
            # léger strum : les voix n'entrent pas pile ensemble
            for k, n in enumerate(voic):
                strum = k * 0.012 if voice_led else 0.0
                raw.append(Note(int(n), b0 + hit + strum, dur, 0.55))
    if voice_led:
        raw = rh.humanize(raw, timing_ms=5, tempo=TEMPO, rng=rng)
    t.events = raw
    return t


# ===========================================================================
# BASS
# ===========================================================================
def build_bass(rng, voiced_chords=None):
    t = Track("bass", dict(BASS)); t.gain = 0.85
    t.fx = [FX("eq", {"lowpass": 2500})]
    raw = []
    for bar in range(BARS):
        b0 = bar * BPBAR
        root = prog_bars[bar][0] - 24
        raw.append(Note(root, b0, 1.6, 0.9))
        raw.append(Note(root + 7, b0 + 2.5, 0.6, 0.7))
    t.events = rh.humanize(raw, timing_ms=6, tempo=TEMPO, rng=rng)
    return t


# ===========================================================================
# MELODY — random (v1) vs expressive (vivant)
# ===========================================================================
def chord_fn_factory():
    def fn(beat):
        bar = int(beat // BPBAR) % 4
        return base_prog[bar]
    return fn


def build_melody_random(rng):
    """Reproduit la mélodie random de l'exp01."""
    t = Track("melody", dict(MEL)); t.gain = 0.6
    t.fx = [FX("delay", {"time_beats": 0.75, "feedback": 0.3, "mix": 0.2}),
            FX("reverb", {"decay": 1.6, "mix": 0.2, "damp": 5000})]
    penta = theory.scale(72, "major_pentatonic", octaves=1)
    positions = [0.0, 1.5, 2.0, 3.5, 4.0, 6.0, 6.5, 7.0]
    for block in range(BARS // 2):
        base = block * 8
        notes = rng.choice(penta, size=len(positions))
        for pos, pitch in zip(positions, notes):
            if rng.random() < 0.75:
                t.add(Note(int(pitch), base + pos, 0.45, 0.6))
    return t


def build_melody_expressive(rng, pushed=False):
    """Mélodie dirigée (contour+motif+ancrage) + notes étrangères expressives."""
    t = Track("melody", dict(MEL)); t.gain = 0.6
    t.fx = [FX("delay", {"time_beats": 0.75, "feedback": 0.3, "mix": 0.2}),
            FX("reverb", {"decay": 1.6, "mix": 0.2, "damp": 5000})]
    chord_fn = chord_fn_factory()
    phrase_grid = [0.0, 0.5, 1.0, 2.0, 2.5, 3.0, 4.0, 5.0, 5.5, 6.0, 7.0]
    contours = ["arch", "ascending", "arch", "descending"]
    ranges = [6, 7, 9, 5]; lows = [0, 1, 2, 0]
    # le climax global est dans la phrase 3 (range le plus haut) vers ses 2/3
    motif = None
    all_pairs = []  # (beat_abs, midi)
    for ph in range(4):
        base = ph * 8
        cfg = mel.PhraseConfig(root_midi=72, scale_intervals=SCALE,
                               contour=contours[ph], range_degrees=ranges[ph],
                               low_degree=lows[ph], step_ratio=0.8, rest_prob=0.16)
        abs_fn = (lambda b, base=base: chord_fn(base + b))
        notes = mel.generate_phrase(phrase_grid, cfg, rng, chord_degrees_at=abs_fn)
        if ph == 0:
            motif = notes
        elif ph == 3 and motif:
            notes = list(motif)
        # notes étrangères : climax dans la phrase 3 (la plus haute)
        climax = (base + 4.0) if ph == 2 else None
        pp = 0.6 if pushed else 0.4
        np_ = 0.4 if pushed else 0.25
        decorated = mel.add_expressive_tones(
            notes, abs_fn, SCALE, 72, rng,
            climax_beat=(4.0 if ph == 2 else None),
            appoggiatura_at_climax=(ph == 2),
            passing_prob=pp, neighbor_prob=np_,
            suspension_prob=0.2 if pushed else 0.12,
            blue_prob=0.15 if pushed else 0.0)
        for (b, m) in decorated:
            all_pairs.append((base + b, m))

    # convertit en Notes avec durées jusqu'à la suivante + vélos (accent temps forts)
    all_pairs.sort()
    raw = []
    for k, (b, m) in enumerate(all_pairs):
        nxt = all_pairs[k + 1][0] if k + 1 < len(all_pairs) else b + 0.5
        dur = min(0.9, max(0.22, (nxt - b) * 0.9))
        strong = abs(b - round(b)) < 1e-6
        vel = 0.72 if strong else 0.56
        raw.append(Note(int(m), b, dur, vel))
    t.events = raw
    return t


# ===========================================================================
# ASSEMBLAGE
# ===========================================================================
def make_v1():
    rng = np.random.default_rng(42)
    s = Song(tempo=TEMPO, key="C", scale="major", name="lofi_v1")
    s.tracks = [build_drums(rng, humanized=False),
                build_bass(rng),
                build_chords(rng, voice_led=False),
                build_melody_random(rng)]
    s.master_fx = list(MASTER)
    return s


def make_vivant(pushed=False):
    rng = np.random.default_rng(7)
    s = Song(tempo=TEMPO, key="C", scale="major",
             name="lofi_vivant" + ("_pousse" if pushed else ""))
    s.tracks = [build_drums(rng, humanized=True),
                build_bass(rng),
                build_chords(rng, voice_led=True),
                build_melody_expressive(rng, pushed=pushed)]
    s.master_fx = list(MASTER)
    return s


if __name__ == "__main__":
    a = make_v1();            render_to_wav(a, R("13_lofi_A_v1.wav"))
    b = make_vivant(False);   render_to_wav(b, R("13_lofi_B_vivant.wav"))
    c = make_vivant(True);    render_to_wav(c, R("13_lofi_C_pousse.wav"))
    b.save(R("13_lofi_B.song.json"))
    print("A v1     :", os.path.relpath(R("13_lofi_A_v1.wav")))
    print("B vivant :", os.path.relpath(R("13_lofi_B_vivant.wav")))
    print("C poussé :", os.path.relpath(R("13_lofi_C_pousse.wav")))
    print("\nB applique : voice leading + notes etrangeres (appoggiature climax) + humanisation")
