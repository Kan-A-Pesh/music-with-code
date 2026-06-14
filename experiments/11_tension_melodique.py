"""
Exp11 — La tension MÉLODIQUE : les notes étrangères qui font chanter une ligne.

Hypothèse (validée par l'instinct de l'utilisateur) : l'émotion vient plus d'une
note de mélodie qui "soupire"/"chante" que d'accords complexes. exp10 a montré
que l'harmonie nue n'émeut pas tant que ça. On teste donc le vocabulaire des
NOTES NON-HARMONIQUES, le vrai moteur expressif d'une mélodie.

Principe d'une note étrangère : elle est dissonante avec l'accord (tombe ENTRE
les notes d'accord) PUIS résout par pas (½ ou 1 ton) vers une note d'accord. Le
"frisson" = le frottement bref suivi du soulagement.

Setup : accord Cmaj7 (C E G B) tenu doucement (pad), et une ligne chantante
(lead doux) au-dessus. On compare une version PLATE (que des notes d'accord, sans
tension = ce que fait le système actuel) à chaque type de note étrangère isolé.

Vocabulaire testé (tous résolus) :
  - passing  : note de passage entre deux notes d'accord (D entre C et E)
  - neighbor : broderie (on quitte une note d'accord et on y revient : E-F-E)
  - appogg.  : appoggiature = on SAUTE sur la dissonance (accentuée) puis on
               résout par pas vers le bas (F accentué -> E). Le "soupir".
  - suspension: une note de l'accord précédent retenue qui devient dissonante
               sur le nouvel accord, puis résout (4->3).
  - escape   : échappée (on quitte par pas, on saute dans l'autre sens).
  - blue     : la b3 (Eb) sur un contexte majeur, résolue vers E ou D (idiome).
  - anticipation: jouer la note d'arrivée AVANT le changement d'accord.
  - double_appoggiatura: deux notes étrangères qui résolvent ensemble (riche).

Sorties : renders/11_<nom>.wav  (lead chantant + pad, instrument expressif)
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))
import numpy as np
import theory
from song import Song, Track, Note, FX
from render import render_to_wav

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)
TEMPO = 72

# Lead "chantant" : triangle doux filtré, portamento-like via attaque douce.
LEAD = {"type": "synth", "wave": "triangle", "cutoff": 2400, "q": 0.7,
        "a": 0.03, "d": 0.25, "s": 0.7, "r": 0.35, "amp": 0.55}
# Pad d'accord doux dessous.
PAD = {"type": "synth", "wave": "saw", "cutoff": 1600, "q": 0.7, "voices": 3,
       "detune": 8, "a": 0.4, "d": 0.6, "s": 0.6, "r": 0.8, "amp": 0.22}

LEAD_FX = [FX("reverb", {"decay": 2.0, "mix": 0.25, "damp": 5500})]
PAD_FX = [FX("eq", {"highpass": 150}), FX("reverb", {"decay": 2.4, "mix": 0.3, "damp": 4000})]

# Accord de fond : Cmaj7, tenu (2 mesures de 4 temps = 8 beats, répété).
CHORD = [48, 52, 55, 59]   # C3 E3 G3 B3 (pad grave pour laisser la place au lead)
BARS = 2
BPBAR = 4.0
TOTAL = BARS * BPBAR


def make(name, lead_notes, accent_positions=()):
    """lead_notes : liste (beat, midi, dur). accent_positions : beats accentués."""
    s = Song(tempo=TEMPO, name=name)
    pad = Track("pad", dict(PAD)); pad.fx = list(PAD_FX); pad.gain = 0.8
    lead = Track("lead", dict(LEAD)); lead.fx = list(LEAD_FX); lead.gain = 0.9
    # pad : Cmaj7 tenu, rejoué chaque cycle
    for rep in range(2):
        base = rep * TOTAL
        for n in CHORD:
            pad.add(Note(n, base, TOTAL * 0.98, 0.5))
    for rep in range(2):
        base = rep * TOTAL
        for (b, m, d) in lead_notes:
            vel = 0.85 if b in accent_positions else 0.6
            lead.add(Note(int(m), base + b, d, vel))
    s.tracks = [pad, lead]
    s.master_fx = [FX("compressor", {"threshold_db": -14, "ratio": 2.0, "makeup_db": 1})]
    render_to_wav(s, R(f"11_{name}.wav"))
    return name


# Notes d'accord disponibles dans l'octave du lead (C4..) : C(60) E(64) G(67) B(71) C(72)
# On construit des phrases simples de 8 beats.
cases = []

# 0 — PLATE : que des notes d'accord, pas de tension (le système actuel).
flat = [(0, 67, 1.0), (1, 64, 1.0), (2, 60, 2.0), (4, 64, 1.0),
        (5, 67, 1.0), (6, 72, 2.0)]
cases.append(make("00_flat_chordtones", flat))

# 1 — PASSING : D (62) en passage entre C(60) et E(64) sur temps faible.
passing = [(0, 67, 1.0), (1, 64, 0.5), (1.5, 62, 0.5), (2, 60, 2.0),
           (4, 64, 1.0), (5, 67, 1.0), (6, 72, 2.0)]
cases.append(make("01_passing", passing))

# 2 — NEIGHBOR : broderie E-F-E (64-65-64), le F frotte puis revient.
neighbor = [(0, 64, 0.5), (0.5, 65, 0.5), (1, 64, 1.0), (2, 60, 2.0),
            (4, 67, 1.0), (5, 65, 0.5), (5.5, 64, 0.5), (6, 64, 2.0)]
cases.append(make("02_neighbor", neighbor))

# 3 — APPOGGIATURE : on SAUTE sur F(65) accentué sur le temps fort, résout ->E(64).
appogg = [(0, 67, 1.0), (1, 64, 1.0), (2, 65, 1.0), (3, 64, 1.0),
          (4, 72, 1.0), (5, 69, 1.0), (6, 67, 2.0)]
cases.append(make("03_appoggiatura", appogg, accent_positions=(2, 5)))

# 4 — SUSPENSION : F(65) tenu du temps précédent sur l'appui, résout ->E(64).
suspension = [(0, 65, 2.0), (2, 64, 2.0), (4, 67, 1.5), (5.5, 65, 0.5),
              (6, 64, 2.0)]
cases.append(make("04_suspension_4-3", suspension, accent_positions=(0, 4)))

# 5 — BLUE NOTE : Eb(63) sur Cmaj, le frisson bluesy, résout ->D(62) ou E(64).
blue = [(0, 67, 1.0), (1, 64, 1.0), (2, 63, 1.0), (3, 62, 1.0),
        (4, 64, 2.0), (6, 67, 2.0)]
cases.append(make("05_blue_note", blue, accent_positions=(2,)))

# 6 — ANTICIPATION : la note d'arrivée jouée avant le "downbeat" du cycle.
#     (ici on anticipe le C aigu en fin de phrase)
anticip = [(0, 64, 1.0), (1, 67, 1.0), (2, 71, 1.5), (3.5, 72, 0.5),
           (4, 60, 2.0), (6, 64, 2.0)]
cases.append(make("06_anticipation", anticip, accent_positions=(3.5,)))

# 7 — DOUBLE APPOGGIATURE : deux étrangères (A 69 + F 65) résolvant (->G 67 + E 64).
double = [(0, 67, 1.0), (1, 64, 1.0), (2, 69, 1.0), (2, 65, 1.0),  # cluster expressif
          (3, 67, 1.0), (3, 64, 1.0), (4, 72, 2.0), (6, 71, 2.0)]
cases.append(make("07_double_appoggiatura", double, accent_positions=(2,)))

# 8 — TENSION CUMULÉE : une phrase qui combine passing + appoggiature + suspension
#     pour entendre une mélodie "qui chante" vs la plate (00).
expressive = [(0, 67, 1.0), (1, 65, 0.5), (1.5, 64, 0.5), (2, 62, 0.5), (2.5, 60, 1.5),
              (4, 69, 1.0), (5, 65, 1.0), (6, 64, 2.0)]
cases.append(make("08_expressive_combo", expressive, accent_positions=(1, 4)))


if __name__ == "__main__":
    print("Tension mélodique (lead chantant + pad Cmaj7) :")
    for c in cases:
        print("  renders/11_" + c + ".wav")
    print("\nÀ comparer : 00_flat (sans tension) vs chaque note étrangère, et surtout")
    print("00_flat vs 08_expressive_combo (la ligne 'qui chante').")
