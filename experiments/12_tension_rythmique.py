"""
Exp12 — La tension RYTHMIQUE : le placement dans le temps crée-t-il de la
tension/du groove indépendamment des notes ?

Méthode : on garde les MÊMES hauteurs (une basse simple + accords) et on ne
change QUE le placement temporel. Si l'effet change, c'est purement rythmique.

La tension rythmique naît de la CONTRADICTION avec la pulsation attendue :
l'oreille prédit où tombe le prochain accent ; jouer ailleurs crée une tension
qui se résout quand on retombe sur la grille.

Mécanismes testés :
  0 STRAIGHT     : tout pile sur les temps (référence "carrée", sans tension).
  1 SYNCOPE      : accents sur les contretemps (le "et"), pas sur les temps.
  2 PUSH         : anticipation — les accords arrivent une croche AVANT le temps
                   (poussent en avant, urgence).
  3 PULL/LAIDBACK: au contraire, légèrement en retard (relax, derrière le temps).
  4 HEMIOLE      : groupement en 3 sur une métrique binaire (3 contre 4),
                   accents tous les 3 demi-temps -> "roule" contre la mesure.
  5 BREAK        : suspension du temps — un silence/trou avant la reprise (drop).
  6 DENSITY_ACCEL: la densité rythmique accélère (croches->doubles->triples)
                   créant une montée de tension vers un point.
  7 DISPLACEMENT : le même motif décalé d'une croche (à contre-temps) puis
                   recalé (résolution).

Sorties : renders/12_<nom>.wav  (drums + basse + stabs, mêmes notes partout)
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
TEMPO = 100
BARS = 4
BPBAR = 4.0
TOTAL = BARS * BPBAR

BASS = {"type": "fm", "ratio": 1.0, "index": 1.3, "index_decay": 1.2,
        "a": 0.004, "d": 0.2, "s": 0.55, "r": 0.12, "amp": 0.85}
STAB = {"type": "synth", "wave": "saw", "cutoff": 1900, "q": 1.0, "voices": 2,
        "detune": 6, "a": 0.005, "d": 0.18, "s": 0.0, "r": 0.12, "amp": 0.4}

# Harmonie fixe : 1 accord par mesure, Am - F - C - G (vamp pop), basse = fonda.
prog = [theory.chord(57, "min7"), theory.chord(53, "maj7"),
        theory.chord(60, "maj7"), theory.chord(55, "dom7")]
ROOTS = [33, 29, 36, 31]   # A1 F1 C2 G1 (basse grave)


def base_drums(kick_pos, snare_pos, hat_pos, hat_vel=None):
    t = Track("drums", {"type": "drums"}); t.gain = 0.9
    for bar in range(BARS):
        b0 = bar * BPBAR
        for p in kick_pos:
            t.add(Note(36, b0 + p, 0.4, 0.95))
        for p in snare_pos:
            t.add(Note(38, b0 + p, 0.3, 0.85))
        for i, p in enumerate(hat_pos):
            v = hat_vel[i % len(hat_vel)] if hat_vel else 0.4
            t.add(Note(42, b0 + p, 0.1, v))
    return t


def render(name, drums, bass_track, stab_track):
    s = Song(tempo=TEMPO, name=name)
    s.tracks = [drums, bass_track, stab_track]
    s.master_fx = [FX("compressor", {"threshold_db": -15, "ratio": 2.5, "makeup_db": 2}),
                   FX("eq", {"highpass": 30})]
    render_to_wav(s, R(f"12_{name}.wav"))
    return name


def bass_at(positions_per_bar, dur=0.4):
    """positions_per_bar : liste de beats (dans la mesure) où jouer la fonda."""
    t = Track("bass", dict(BASS)); t.gain = 0.85
    t.fx = [FX("eq", {"lowpass": 2200})]
    for bar in range(BARS):
        b0 = bar * BPBAR
        for p in positions_per_bar:
            t.add(Note(ROOTS[bar], b0 + p, dur, 0.85))
    return t


def stab_at(positions_per_bar, dur=0.25):
    t = Track("stab", dict(STAB)); t.gain = 0.6
    t.fx = [FX("reverb", {"decay": 1.0, "mix": 0.15})]
    for bar in range(BARS):
        b0 = bar * BPBAR
        for p in positions_per_bar:
            for n in prog[bar][1:]:   # haut de l'accord
                t.add(Note(n, b0 + p, dur, 0.6))
    return t


cases = []

# 0 — STRAIGHT : kick 4/4, basse sur les temps, stabs sur les temps.
d = base_drums([0,1,2,3], [1,3], [i*0.5 for i in range(8)])
cases.append(render("00_straight", d, bass_at([0,1,2,3]), stab_at([0,1,2,3])))

# 1 — SYNCOPE : basse et stabs sur les CONTRETEMPS (0.5,1.5,2.5,3.5).
d = base_drums([0,2], [1,3], [i*0.5 for i in range(8)])
cases.append(render("01_syncope", d, bass_at([0.5,1.5,2.5,3.5]),
                    stab_at([0.5,1.5,2.5,3.5])))

# 2 — PUSH : stabs anticipés une croche AVANT chaque temps (poussent).
#     basse joue la fonda anticipée (sur le "et" précédant le downbeat).
push_pos = [3.5+0]  # anticipation du downbeat suivant -> on met sur 0 et anticipe interne
d = base_drums([0,1,2,3], [1,3], [i*0.5 for i in range(8)])
# stabs sur 0.5 avant chaque temps fort: -0.5 du temps = 1.5,2.5,3.5 + anticipe le 0 par 3.5 barre precedente (approx)
cases.append(render("02_push", d, bass_at([0,2]),
                    stab_at([1.5, 2.5, 3.5])))

# 3 — PULL / LAID-BACK : tout légèrement en retard (+0.08 beat).
lag = 0.09
d = base_drums([0,1,2,3], [1+lag,3+lag], [i*0.5+lag for i in range(8)])
cases.append(render("03_laidback", d, bass_at([0+lag,1+lag,2+lag,3+lag]),
                    stab_at([0+lag,2+lag])))

# 4 — HEMIOLE : accents groupés par 3 demi-temps (3 contre 4). Stabs tous les 1.5 beats.
hemiole_pos = [0, 1.5, 3.0]  # dans une mesure de 4 -> roule
d = base_drums([0,1,2,3], [], [i*0.5 for i in range(8)])
cases.append(render("04_hemiole", d, bass_at([0,1,2,3]),
                    stab_at([0, 1.5, 3.0])))

# 5 — BREAK : mesure 3 = silence (drop), puis reprise mesure 4.
def drums_with_break():
    t = Track("drums", {"type":"drums"}); t.gain=0.9
    for bar in range(BARS):
        if bar == 2:  # break : on coupe (juste un crash en fin)
            t.add(Note(46, bar*BPBAR + 3.5, 0.3, 0.6))
            continue
        b0 = bar*BPBAR
        for p in [0,1,2,3]: t.add(Note(36,b0+p,0.4,0.95))
        for p in [1,3]: t.add(Note(38,b0+p,0.3,0.85))
        for i in range(8): t.add(Note(42,b0+i*0.5,0.1,0.4))
    return t
def bass_with_break():
    t = Track("bass", dict(BASS)); t.gain=0.85; t.fx=[FX("eq",{"lowpass":2200})]
    for bar in range(BARS):
        if bar == 2: continue
        for p in [0,1,2,3]: t.add(Note(ROOTS[bar], bar*BPBAR+p, 0.4, 0.85))
    return t
cases.append(render("05_break", drums_with_break(), bass_with_break(),
                    stab_at([0,1,2,3])))

# 6 — DENSITY ACCEL : la densité des stabs accélère sur 4 mesures (montée).
def stab_accel():
    t = Track("stab", dict(STAB)); t.gain=0.6; t.fx=[FX("reverb",{"decay":1.0,"mix":0.15})]
    grids = [[0,2], [0,1,2,3], [i*0.5 for i in range(8)], [i*0.25 for i in range(16)]]
    for bar in range(BARS):
        for p in grids[bar]:
            for n in prog[bar][1:]:
                t.add(Note(n, bar*BPBAR+p, 0.2, 0.55))
    return t
d = base_drums([0,1,2,3], [1,3], [i*0.5 for i in range(8)])
cases.append(render("06_density_accel", d, bass_at([0,1,2,3]), stab_accel()))

# 7 — DISPLACEMENT : motif de basse décalé d'une croche (mesures 2-3) puis recalé.
def bass_displaced():
    t = Track("bass", dict(BASS)); t.gain=0.85; t.fx=[FX("eq",{"lowpass":2200})]
    motif = [0, 0.75, 1.5, 2.5]   # un motif
    for bar in range(BARS):
        shift = 0.5 if bar in (1,2) else 0.0   # décalé puis résolu
        for p in motif:
            pos = (p + shift) % BPBAR
            t.add(Note(ROOTS[bar], bar*BPBAR+pos, 0.35, 0.8))
    return t
d = base_drums([0,1,2,3], [1,3], [i*0.5 for i in range(8)])
cases.append(render("07_displacement", d, bass_displaced(), stab_at([0,2])))


if __name__ == "__main__":
    print("Tension rythmique (mêmes notes, placement différent) :")
    for c in cases:
        print("  renders/12_" + c + ".wav")
    print("\nRepère : 00_straight (carré). Compare chaque mécanisme à lui.")
