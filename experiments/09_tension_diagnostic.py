"""
Exp09 — Diagnostic des tensions : chaque mécanisme ISOLÉ et NU.

Feedback exp08 : tensions "forcées/fausses", mélodie "fausses notes", A>B.
Avant tout LLM, il faut COMPRENDRE ce qui sonne juste ou non. On isole donc
chaque tension :
  - piano seul, timbre clair (PAS de batterie/mélodie/master lo-fi qui masquent)
  - AVEC voice leading (l'hypothèse n°1 : l'exp08 empilait les accords en bloc)
  - chaque mécanisme joué dans son contexte minimal : accord(s) avant -> tension
    -> résolution, en boucle lente pour bien entendre.

Chaque rendu = un petit cycle répété 2x, lent (1 accord = 2 beats), pour juger.

Sorties : renders/09_<nom>.wav  (un par mécanisme + une référence lisse)
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))
import numpy as np
import theory, synth
from song import Song, Track, Note, FX
from render import render_to_wav
import voicing as vo

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)
TEMPO = 70

# Piano clair, doux mais net — PAS de lo-fi crush. On veut entendre l'harmonie.
PIANO = {"type": "fm", "ratio": 2.0, "index": 1.6, "index_decay": 3.0,
         "a": 0.005, "d": 0.8, "s": 0.35, "r": 0.6, "amp": 0.5}
REVERB = FX("reverb", {"decay": 1.6, "mix": 0.18, "damp": 5000})


def chords_track(voicings, beats_per_chord=2.0, repeats=2, root_oct_bass=True):
    """Joue une suite de voicings (listes MIDI), chacun beats_per_chord, en boucle.
    Ajoute une basse = fondamentale de chaque accord (octave grave)."""
    t = Track("piano", dict(PIANO)); t.fx = [FX("eq", {"highpass": 120}), REVERB]
    b = Track("bass", {"type": "fm", "ratio": 1.0, "index": 1.0, "index_decay": 1.0,
                       "a": 0.005, "d": 0.4, "s": 0.5, "r": 0.2, "amp": 0.8})
    b.fx = [FX("eq", {"lowpass": 2200})]
    pos = 0.0
    for _ in range(repeats):
        for v in voicings:
            for n in v:
                t.add(Note(int(n), pos, beats_per_chord * 0.95, 0.6))
            # basse : fondamentale = la note la plus grave ramenée 1 octave bas
            root = min(v) - 12
            b.add(Note(int(root), pos, beats_per_chord * 0.95, 0.7))
            pos += beats_per_chord
    return t, b


def render_case(name, voicings, **kw):
    s = Song(tempo=TEMPO, name=name)
    t, b = chords_track(voicings, **kw)
    s.tracks = [t, b]
    # PAS de master lo-fi : juste un léger glue
    s.master_fx = [FX("compressor", {"threshold_db": -14, "ratio": 2.0,
                                     "makeup_db": 1})]
    render_to_wav(s, R(f"09_{name}.wav"))
    return name


# ===========================================================================
# Progression de base : Cmaj7 - Am7 - Dm7 - G7  (en classes -> voicings leadés)
# ===========================================================================
prog_pcs = [theory.chord(60, "maj7"), theory.chord(57, "min7"),
            theory.chord(62, "min7"), theory.chord(67, "dom7")]

# REF 0 : progression lisse SANS voice leading (position fondamentale brute)
#         = ce que faisait l'exp08. Pour comparer.
def brute(pcs):
    return [sorted(c) for c in pcs]

# REF 1 : progression lisse AVEC voice leading
v0 = vo.initial_voicing(prog_pcs[0], center=64)
led = vo.lead_voicings(prog_pcs, v0)

cases = []
cases.append(render_case("00_brute_no_voiceleading", brute(prog_pcs)))
cases.append(render_case("01_ref_voiceled", led))

# ---------------------------------------------------------------------------
# CAS 2 : suspension sus4 -> 3 sur le G7 (dernier accord)
#   on voice-lead Cmaj7 Am7 Dm7, puis Gsus4 -> G7 (2 sous-accords)
# ---------------------------------------------------------------------------
gsus = theory.chord(67, "sus4") + [theory.chord(67, "dom7")[3]]  # G sus4 + 7e
g7 = theory.chord(67, "dom7")
seq2_pcs = [prog_pcs[0], prog_pcs[1], prog_pcs[2], gsus, g7]
v2_0 = vo.initial_voicing(seq2_pcs[0], 64)
led2 = vo.lead_voicings(seq2_pcs, v2_0)
# durées : les 3 premiers 2 beats, sus 1 beat, g7 1 beat -> on rejoue à la main
def render_suspension():
    s = Song(tempo=TEMPO, name="02_suspension")
    t = Track("piano", dict(PIANO)); t.fx=[FX("eq",{"highpass":120}),REVERB]
    b = Track("bass", {"type":"fm","ratio":1.0,"index":1.0,"index_decay":1.0,
                       "a":0.005,"d":0.4,"s":0.5,"r":0.2,"amp":0.8})
    b.fx=[FX("eq",{"lowpass":2200})]
    durs = [2,2,2,1,1]
    pos=0.0
    for _ in range(2):
        for v,d in zip(led2,durs):
            for n in v: t.add(Note(int(n),pos,d*0.95,0.6))
            b.add(Note(int(min(v)-12),pos,d*0.95,0.7)); pos+=d
    s.tracks=[t,b]; s.master_fx=[FX("compressor",{"threshold_db":-14,"ratio":2.0,"makeup_db":1})]
    render_to_wav(s, R("09_02_suspension.wav")); return "02_suspension"
cases.append(render_suspension())

# ---------------------------------------------------------------------------
# CAS 3 : V7/V secondaire. Cmaj7 Am7 | D7(=V/V) G7 | -> Cmaj7
#   D7 doit mener à G7 (sa résolution). On insère D7 à la place de Dm7.
# ---------------------------------------------------------------------------
d7 = theory.chord(62, "dom7")          # D7 = V/V
seq3_pcs = [prog_pcs[0], prog_pcs[1], d7, prog_pcs[3], prog_pcs[0]]
v3_0 = vo.initial_voicing(seq3_pcs[0],64)
led3 = vo.lead_voicings(seq3_pcs, v3_0)
cases.append(render_case("03_secondary_dom", led3))

# Variante 3b : Dm7 -> D7 -> G7 (le naturel PUIS la version altérée, contraste)
seq3b = [prog_pcs[2], d7, prog_pcs[3], prog_pcs[0]]
led3b = vo.lead_voicings(seq3b, vo.initial_voicing(seq3b[0],64))
cases.append(render_case("03b_dm7_then_D7_to_G7", led3b))

# ---------------------------------------------------------------------------
# CAS 4 : emprunt modal bVI (Abmaj) en Do majeur.
#   Cmaj7 - Abmaj - Fmaj(IV) - G7 : le bVI emprunté au mineur parallèle.
# ---------------------------------------------------------------------------
ab = theory.chord(56, "maj")   # Ab major (bVI)
f = theory.chord(65, "maj")
seq4 = [prog_pcs[0], ab, f, prog_pcs[3]]
led4 = vo.lead_voicings(seq4, vo.initial_voicing(seq4[0],64))
cases.append(render_case("04_modal_borrow_bVI", led4))

# Variante 4b : bVII (Bbmaj) - plus pop/rock
bb = theory.chord(58, "maj")
seq4b = [prog_pcs[0], bb, f, prog_pcs[0]]
led4b = vo.lead_voicings(seq4b, vo.initial_voicing(seq4b[0],64))
cases.append(render_case("04b_modal_borrow_bVII", led4b))

# ---------------------------------------------------------------------------
# CAS 5 : iv mineur emprunté (Fm) - la "cadence plagale mineure", très émouvante
#   Cmaj7 - F(IV) - Fm(iv) - Cmaj7 : le passage IV -> iv -> I est un classique.
# ---------------------------------------------------------------------------
fm = theory.chord(65, "min")
seq5 = [prog_pcs[0], f, fm, prog_pcs[0]]
led5 = vo.lead_voicings(seq5, vo.initial_voicing(seq5[0],64))
cases.append(render_case("05_minor_iv_plagal", led5))


if __name__ == "__main__":
    print("Rendus diagnostic (piano clair, voice-leadé, sans lo-fi) :")
    for c in cases:
        print("  renders/09_" + c + ".wav")
    print("\nÀ comparer en priorité :")
    print("  00_brute (sans voice leading) vs 01_ref_voiceled : entend-on déjà la différence ?")
    print("  Puis chaque tension par rapport à 01_ref.")
