"""
Exp10 — Où est la limite de la tension ? (enquête en 3 axes)

Acquis exp09 : avec voice leading, les tensions "sages" (suspension, V/V,
emprunts modaux iv/bVI/bVII) sonnent TOUTES justes. Le voicing était la cause
racine du "faux" de l'exp08.

Question de recherche maintenant : jusqu'où peut-on aller ? Qu'est-ce qui fait
basculer une tension d'"expressive" à "fausse" ? Est-ce vraiment la résolution ?

Tout est joué au PIANO CLAIR voice-leadé (knowledge/voicing.py), sans lo-fi,
pour juger la pure harmonie.

  AXE A — gradient de dissonance sur la dominante (du doux au cluster).
  AXE B — mécanismes idiomatiques avancés (tritone sub, dim passing, alt).
  AXE C — le MÊME accord de tension, résolu correctement vs laissé en l'air.

Sorties : renders/10_<axe>_<nom>.wav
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

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)
TEMPO = 70

PIANO = {"type": "fm", "ratio": 2.0, "index": 1.6, "index_decay": 3.0,
         "a": 0.005, "d": 0.8, "s": 0.35, "r": 0.6, "amp": 0.5}
REVERB = FX("reverb", {"decay": 1.6, "mix": 0.18, "damp": 5000})


def play_sequence(name, chords_midi, durs=None, repeats=2, bass=True):
    """chords_midi : liste de listes MIDI (déjà voicées). Joue en boucle lente."""
    if durs is None:
        durs = [2.0] * len(chords_midi)
    s = Song(tempo=TEMPO, name=name)
    t = Track("piano", dict(PIANO)); t.fx = [FX("eq", {"highpass": 120}), REVERB]
    b = Track("bass", {"type": "fm", "ratio": 1.0, "index": 1.0, "index_decay": 1.0,
                       "a": 0.005, "d": 0.4, "s": 0.5, "r": 0.2, "amp": 0.8})
    b.fx = [FX("eq", {"lowpass": 2200})]
    pos = 0.0
    for _ in range(repeats):
        for v, d in zip(chords_midi, durs):
            for n in v:
                t.add(Note(int(n), pos, d * 0.95, 0.6))
            if bass:
                b.add(Note(int(min(v) - 12), pos, d * 0.95, 0.7))
            pos += d
    s.tracks = [t, b] if bass else [t]
    s.master_fx = [FX("compressor", {"threshold_db": -14, "ratio": 2.0, "makeup_db": 1})]
    render_to_wav(s, R(f"10_{name}.wav"))
    return name


def lead(pcs_list, center=64):
    """Voice-lead une liste d'accords donnés en classes/MIDI."""
    return vo.lead_voicings(pcs_list, vo.initial_voicing(pcs_list[0], center))


C = theory.chord(60, "maj7")        # Cmaj7 cible de repos
cases = []

# ===========================================================================
# AXE A — GRADIENT DE DISSONANCE sur la dominante G -> C
#   On garde C - ... - G? - C, en durcissant le G à chaque fois.
# ===========================================================================
G7    = theory.chord(67, "dom7")                    # G B D F
G9    = theory.chord(67, "dom7") + [69]             # + A (9)
G7b9  = theory.chord(67, "dom7") + [68]             # + Ab (b9)  tension forte
G7s9  = theory.chord(67, "dom7") + [70]             # + A# (#9)  "Hendrix"
G7alt = [67, 71, 65, 68, 70]                        # G B F Ab A# (b9 #9, no5) altéré
Gclust= [67, 68, 69, 70, 71]                        # cluster chromatique (cassé exprès)

for nm, g in [("A0_G7", G7), ("A1_G9", G9), ("A2_G7b9", G7b9),
              ("A3_G7s9_hendrix", G7s9), ("A4_G7alt", G7alt),
              ("A5_Gcluster_broken", Gclust)]:
    seq = lead([C, g, C])
    cases.append(play_sequence(nm, seq, durs=[2, 2, 2]))

# ===========================================================================
# AXE B — MÉCANISMES IDIOMATIQUES AVANCÉS
# ===========================================================================
# B1 : substitution tritonique. Db7 remplace G7 (même triton F-B ~ F-Cb).
#      C - Db7 - C : la basse descend chromatiquement Db->C, très jazz.
Db7 = theory.chord(61, "dom7")
cases.append(play_sequence("B1_tritone_sub_Db7", lead([C, Db7, C]), durs=[2,2,2]))

# B2 : accord diminué de passage. C - C#dim7 - Dm7 : le dim relie C et Dm.
Csharpdim = theory.chord(61, "dim7")
Dm7 = theory.chord(62, "min7")
cases.append(play_sequence("B2_passing_dim", lead([C, Csharpdim, Dm7, C]), durs=[2,2,2,2]))

# B3 : ii-V altéré complet jazz : Dm7 - G7alt - Cmaj7
cases.append(play_sequence("B3_iiV_alt", lead([Dm7, G7alt, C]), durs=[2,2,2]))

# B4 : chromatic mediant. C - E (mediant chromatique majeur) - C. Coloré cinéma.
E = theory.chord(64, "maj")
cases.append(play_sequence("B4_chromatic_mediant_E", lead([C, E, C]), durs=[2,2,2]))

# B5 : Neapolitan. C - Dbmaj (bII) - G7 - C. Couleur classique dramatique.
Db = theory.chord(61, "maj")
cases.append(play_sequence("B5_neapolitan_bII", lead([C, Db, G7, C]), durs=[2,2,2,2]))

# ===========================================================================
# AXE C — LE CONTRAT tension -> résolution
#   Même accord de tension (G7b9). Une fois RÉSOLU sur C (attendu),
#   une fois LAISSÉ EN L'AIR (s'arrête sur la tension), une fois MAL résolu
#   (résout sur un accord lointain non préparé).
# ===========================================================================
# C1 : résolu correctement  C - G7b9 - C
cases.append(play_sequence("C1_resolved", lead([C, G7b9, C]), durs=[2,2,4], repeats=2))
# C2 : non résolu (finit sur la tension, en boucle -> jamais de repos)
cases.append(play_sequence("C2_unresolved_loop", lead([C, G7b9]), durs=[2,2], repeats=3))
# C3 : mal résolu (G7b9 -> Ebmaj lointain, pas la résolution attendue)
Eb = theory.chord(63, "maj")
cases.append(play_sequence("C3_misresolved", lead([C, G7b9, Eb]), durs=[2,2,4], repeats=2))


if __name__ == "__main__":
    print("AXE A — gradient de dissonance (G7 -> ... -> cluster) :")
    for c in cases[:6]: print("  renders/10_" + c + ".wav")
    print("AXE B — mécanismes idiomatiques avancés :")
    for c in cases[6:11]: print("  renders/10_" + c + ".wav")
    print("AXE C — contrat tension->résolution :")
    for c in cases[11:]: print("  renders/10_" + c + ".wav")
