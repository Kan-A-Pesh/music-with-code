"""
Exp03 — Mélodie dirigée vs random (A/B).

Feedback exp01 : la mélodie avait "notes OK mais phrasé random" (c'était du
rng.choice pentatonique pur). On teste knowledge/melody.py qui génère un phrasé
avec contour, mouvement conjoint, ancrage harmonique, motif+variation.

Sortie : pour comparer honnêtement, on rend la mélodie SEULE puis EN CONTEXTE
(avec accords+basse+drums de l'exp01), en versions old et new.
  renders/03_melody_old_solo.wav   renders/03_melody_new_solo.wav
  renders/03_melody_old_mix.wav    renders/03_melody_new_mix.wav
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))
import numpy as np
import theory
from song import Song, Track, Note, FX
from render import render_to_wav
import melody as mel

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)

TEMPO = 75
BARS = 8
BPBAR = 4.0

# même harmonie que l'exp01 : Cmaj7 - Am7 - Dm7 - G7
prog = theory.progression(60, ["I", "vi", "ii", "V"], key="major", sevenths=True)
SCALE = theory.SCALES["major"]   # Do majeur (la penta marchait, mais on enrichit)
ROOT = 72                         # registre de la mélodie : autour de C5

MEL_INSTR = {"type": "synth", "wave": "triangle", "cutoff": 2600, "q": 0.7,
             "a": 0.01, "d": 0.2, "s": 0.5, "r": 0.25, "amp": 0.5}
MEL_FX = [FX("delay", {"time_beats": 0.75, "feedback": 0.3, "mix": 0.2}),
          FX("reverb", {"decay": 1.6, "mix": 0.2, "damp": 5000})]


# ----------------------------------------------------------------------------
# ANCIEN : random pentatonique (reproduit exp01)
# ----------------------------------------------------------------------------
def build_old() -> Track:
    rng = np.random.default_rng(42)
    penta = theory.scale(72, "major_pentatonic", octaves=1)
    positions = [0.0, 1.5, 2.0, 3.5, 4.0, 6.0, 6.5, 7.0]
    t = Track("melody", dict(MEL_INSTR)); t.fx = list(MEL_FX); t.gain = 0.6
    for block in range(BARS // 2):
        base = block * 8
        notes = rng.choice(penta, size=len(positions))
        for pos, pitch in zip(positions, notes):
            if rng.random() < 0.75:
                t.add(Note(int(pitch), base + pos, 0.45, 0.6))
    return t


# ----------------------------------------------------------------------------
# NOUVEAU : phrasé dirigé via knowledge/melody.py
# ----------------------------------------------------------------------------
def chord_degrees_at_factory():
    """Renvoie une fn beat -> degrés (dans Do majeur) des notes de l'accord courant."""
    def fn(beat):
        bar = int(beat // BPBAR) % 4
        chord_midi = prog[bar]
        # convertit chaque note d'accord en degré de la gamme de Do majeur
        degs = []
        for m in chord_midi:
            rel = (m - 60) % 12
            if rel in SCALE:
                degs.append(SCALE.index(rel))
        return degs
    return fn


def build_new() -> Track:
    rng = np.random.default_rng(7)
    t = Track("melody", dict(MEL_INSTR)); t.fx = list(MEL_FX); t.gain = 0.6
    chord_fn = chord_degrees_at_factory()

    # Structure : 4 phrases de 2 mesures. Motif A (arche) en phrase 1,
    # variations en 2-3, retour/clôture en 4. Contour global = grande arche
    # (climax vers la phrase 3).
    # Grille rythmique d'une phrase de 2 mesures (croches/noires variées) :
    phrase_grid = [0.0, 0.5, 1.0, 2.0, 2.5, 3.0, 4.0, 5.0, 5.5, 6.0, 7.0]

    contours = ["arch", "ascending", "arch", "descending"]
    ranges   = [6, 7, 9, 5]          # le climax (phrase 3) monte plus haut
    lows     = [0, 1, 2, 0]

    motif = None
    for ph in range(4):
        base = ph * 8
        cfg = mel.PhraseConfig(
            root_midi=ROOT, scale_intervals=SCALE,
            contour=contours[ph], range_degrees=ranges[ph],
            low_degree=lows[ph], step_ratio=0.8, rest_prob=0.16)
        # accord-fn décalée sur le beat absolu
        abs_fn = (lambda b, base=base: chord_fn(base + b))
        notes = mel.generate_phrase(phrase_grid, cfg, rng, chord_degrees_at=abs_fn)

        # motif/variation : phrase 1 = motif, phrase 2 = variation transposée,
        # phrase 4 reprend le motif (clôture).
        if ph == 0:
            motif = notes
        elif ph == 1 and motif:
            notes = mel.vary_motif(motif, rng, transpose=0, invert=False)
            # ré-ancre les notes du motif sur l'harmonie de cette phrase
            notes = [(b, (mel.snap_to_scale(m, ROOT, SCALE) if m else None)) for b, m in notes]
        elif ph == 3 and motif:
            notes = [(b, (m if m else None)) for b, m in motif]  # reprise

        # durées : note tenue jusqu'à la prochaine, capée ; vélocité accentue temps forts
        for k, (b, midi) in enumerate(notes):
            if midi is None:
                continue
            nxt = notes[k+1][0] if k+1 < len(notes) else phrase_grid[-1] + 0.5
            dur = min(0.9, max(0.25, (nxt - b) * 0.9))
            strong = abs(b - round(b)) < 1e-6
            vel = 0.7 if strong else 0.55
            # léger swing sur les demi-temps
            bb = b + (0.06 if not strong else 0.0)
            t.add(Note(int(midi), base + bb, dur, vel))
    return t


# ----------------------------------------------------------------------------
# Backing : accords + basse + drums (repris de l'exp01, sans la mélodie)
# ----------------------------------------------------------------------------
def build_backing() -> Song:
    s = Song.load(R("01_lofi.song.json"))
    s.tracks = [t for t in s.tracks if t.name != "melody"]
    return s


def render_variant(name: str, mel_track: Track):
    # solo
    s_solo = Song(tempo=TEMPO, key="C", scale="major", name=f"mel_{name}_solo")
    s_solo.tracks = [mel_track]
    render_to_wav(s_solo, R(f"03_melody_{name}_solo.wav"))
    # mix
    s_mix = build_backing()
    s_mix.tracks.append(mel_track)
    s_mix.master_fx = Song.load(R("01_lofi.song.json")).master_fx
    render_to_wav(s_mix, R(f"03_melody_{name}_mix.wav"))


if __name__ == "__main__":
    render_variant("old", build_old())
    render_variant("new", build_new())
    print("Rendus :")
    for n in ["old_solo", "new_solo", "old_mix", "new_mix"]:
        print("  renders/03_melody_" + n + ".wav")
