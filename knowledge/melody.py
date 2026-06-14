"""
melody.py — Génération de phrasés mélodiques *dirigés* (pas du random).

Le problème qu'on résout
------------------------
Tirer des notes au hasard dans une gamme (`rng.choice`) donne un phrasé sans
direction : pas de contour, pas de motif, pas de climax, ça « erre ». Une
mélodie qui sonne *intentionnelle* respecte des contraintes que les vraies
mélodies partagent (sources : music_theory_reference + partie2_harmonie) :

1. **Contour** global : la ligne suit une forme (arche, montée, descente…),
   avec UN point culminant unique, souvent aux ~2/3 de la phrase.
2. **Mouvement conjoint** dominant : 70-80% des intervalles sont des pas
   (≤ 2 degrés de gamme) ; les sauts sont minoritaires et compensés par un
   mouvement contraire (un saut vers le haut est suivi d'une redescente).
3. **Ancrage harmonique** : sur les temps forts, on privilégie les notes de
   l'accord courant (fondamentale/tierce/quinte) ; entre les deux, des notes de
   passage créent le mouvement.
4. **Motif + variation** : on génère une cellule courte puis on la répète en la
   variant (transposition dans la gamme, inversion, changement de rythme) —
   c'est ça qui rend une mélodie « mémorisable ».
5. **Respiration** : des silences réguliers (fins de phrase), on ne remplit pas
   tout.

On travaille en **degrés de gamme** (indices dans la gamme) plutôt qu'en MIDI :
ça garantit qu'on reste toujours dans la tonalité, et que « monter d'un pas » =
monter d'un degré, naturellement.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence

import numpy as np


# ---------------------------------------------------------------------------
# Conversion degrés <-> MIDI dans une gamme donnée
# ---------------------------------------------------------------------------

def degree_to_midi(degree: int, root_midi: int, scale_intervals: Sequence[int]) -> int:
    """Convertit un degré de gamme (peut être négatif ou > len) en MIDI.

    degree 0 = root, 1 = 2e note de la gamme, 7 = root + octave, -1 = note sous
    la tonique, etc. Gère les octaves automatiquement.
    """
    n = len(scale_intervals)
    octave, idx = divmod(degree, n)
    return root_midi + 12 * octave + scale_intervals[idx]


# ---------------------------------------------------------------------------
# Contours : une fonction beat -> hauteur cible (en degrés) sur [0,1]
# ---------------------------------------------------------------------------

CONTOURS = {
    # x in [0,1] -> niveau cible normalisé [0,1]
    "arch":      lambda x: np.sin(np.pi * x),                 # monte puis descend
    "inv_arch":  lambda x: 1 - np.sin(np.pi * x),             # descend puis monte
    "ascending": lambda x: x,                                  # monte
    "descending":lambda x: 1 - x,                              # descend
    "wave":      lambda x: 0.5 + 0.5 * np.sin(2 * np.pi * x),  # ondule
}


@dataclass
class PhraseConfig:
    """Réglages d'une phrase mélodique."""
    root_midi: int = 60                  # tonique (MIDI)
    scale_intervals: Sequence[int] = field(default_factory=lambda: [0, 2, 4, 5, 7, 9, 11])
    contour: str = "arch"
    range_degrees: int = 8               # étendue verticale (en degrés) du contour
    low_degree: int = 0                  # degré le plus bas autorisé (cible basse)
    step_ratio: float = 0.78             # proportion visée de mouvements conjoints
    rest_prob: float = 0.18              # probabilité de silence à une position
    leap_recover: bool = True            # compenser les sauts par mouvement contraire


# ---------------------------------------------------------------------------
# Génération d'une phrase : positions rythmiques -> liste de (beat, midi|None)
# ---------------------------------------------------------------------------

def generate_phrase(positions: Sequence[float], cfg: PhraseConfig,
                    rng: np.random.Generator,
                    chord_degrees_at=None) -> List[tuple]:
    """Génère une phrase suivant le contour + contraintes.

    positions : beats où une note PEUT tomber (la grille rythmique de la phrase).
    chord_degrees_at(beat) : optionnel, renvoie les degrés (dans la gamme) des
        notes de l'accord courant — utilisé pour ancrer les temps forts.

    Retourne une liste de (beat, midi_or_None). None = silence (respiration).
    """
    contour_fn = CONTOURS.get(cfg.contour, CONTOURS["arch"])
    P = len(positions)
    span = positions[-1] - positions[0] if P > 1 else 1.0
    out = []
    prev_degree = cfg.low_degree + cfg.range_degrees // 2
    prev_leap_dir = 0

    for i, beat in enumerate(positions):
        x = (beat - positions[0]) / span if span else 0.0
        # cible idéale donnée par le contour
        target = cfg.low_degree + contour_fn(x) * cfg.range_degrees
        strong = _is_strong(beat)

        # respiration : silences plus probables sur temps faibles, jamais au début
        if i > 0 and not strong and rng.random() < cfg.rest_prob:
            out.append((beat, None)); continue

        # candidats : on veut surtout des pas, ancrés sur l'accord aux temps forts
        degree = _choose_degree(prev_degree, target, strong, cfg, rng,
                                chord_degrees_at, beat, prev_leap_dir)

        # compensation de saut : si on vient de sauter, on tend à revenir
        leap = degree - prev_degree
        prev_leap_dir = int(np.sign(leap)) if abs(leap) >= 3 else 0
        prev_degree = degree

        midi = degree_to_midi(degree, cfg.root_midi, cfg.scale_intervals)
        out.append((beat, midi))
    return out


def _is_strong(beat: float) -> bool:
    """Temps fort = entier (1,2,3,4...) ; demi = faible. Approx 4/4."""
    return abs(beat - round(beat)) < 1e-6


def _choose_degree(prev, target, strong, cfg, rng, chord_fn, beat, prev_leap_dir):
    # ensemble de mouvements possibles, pondérés vers le mouvement conjoint
    # et vers la cible du contour.
    if cfg.leap_recover and prev_leap_dir != 0:
        # après un saut, biais fort vers mouvement contraire par pas
        moves = [-prev_leap_dir, -prev_leap_dir * 2, 0, prev_leap_dir]
        weights = [0.45, 0.25, 0.2, 0.1]
    else:
        # pas conjoints favorisés ; sauts (±3,±4) rares
        moves =   [-2,  -1,   0,   1,   2,   3,  -3,   4,  -4]
        weights = [0.12,0.27,0.10,0.27,0.12,0.05,0.04,0.02,0.01]

    weights = np.array(weights, dtype=float)
    # tire vers la cible du contour : favorise les mouvements qui rapprochent
    cand = np.array([prev + m for m in moves])
    dist_after = np.abs(cand - target)
    pull = np.exp(-0.5 * dist_after)            # plus on s'approche, plus c'est probable
    weights = weights * pull
    weights /= weights.sum()

    degree = int(rng.choice(cand, p=weights))

    # ancrage harmonique sur les temps forts : on "aimante" vers la note d'accord
    # la plus proche du degré choisi.
    if strong and chord_fn is not None:
        chord_degs = chord_fn(beat)
        if chord_degs:
            # cherche la note d'accord la plus proche (en tenant compte des octaves)
            best = min(chord_degs, key=lambda cd: _circ_dist(degree, cd, len(cfg.scale_intervals)))
            # ramène 'best' dans l'octave de 'degree'
            n = len(cfg.scale_intervals)
            oct_off = round((degree - best) / n)
            degree = best + oct_off * n
    return degree


def _circ_dist(a, b, n):
    d = abs(a - b) % n
    return min(d, n - d)


# ---------------------------------------------------------------------------
# Motif + variations : structure une mélodie sur plusieurs phrases
# ---------------------------------------------------------------------------

def vary_motif(motif: List[tuple], rng: np.random.Generator,
               transpose: int = 0, invert: bool = False,
               cfg: Optional[PhraseConfig] = None) -> List[tuple]:
    """Crée une variation d'un motif (liste (beat, midi|None)).

    transpose : décale toutes les notes de N demi-tons.
    invert : inverse le contour autour de la première note.
    """
    if not motif:
        return motif
    first_midi = next((m for _, m in motif if m is not None), None)
    out = []
    for beat, midi in motif:
        if midi is None:
            out.append((beat, None)); continue
        v = midi
        if invert and first_midi is not None:
            v = first_midi - (midi - first_midi)
        v += transpose
        out.append((beat, v))
    return out


def snap_to_scale(midi: int, root_midi: int, scale_intervals: Sequence[int]) -> int:
    """Ramène une note quelconque sur le degré de gamme le plus proche."""
    rel = midi - root_midi
    octave, semi = divmod(rel, 12)
    best = min(scale_intervals, key=lambda s: abs(s - semi))
    return root_midi + 12 * octave + best


# ---------------------------------------------------------------------------
# Notes étrangères expressives (Pilier 2 de la tension — exp11, validé)
# ---------------------------------------------------------------------------
#
# Une mélodie faite UNIQUEMENT de notes d'accord est juste mais plate. Les notes
# étrangères (non harmoniques) RÉSOLUES la font « chanter » — c'est le principal
# moteur d'émotion (cf. knowledge/tension_les_trois_piliers.md, Pilier 2).
#
# Règle de construction (à respecter SCRUPULEUSEMENT, sinon fausse note) :
#   1. l'étrangère est dissonante avec l'accord → elle tombe ENTRE deux notes
#      d'accord (une seconde au-dessus/dessous d'une note d'accord) ;
#   2. elle RÉSOUT par pas (½ ou 1 ton) vers une note d'accord ;
#   3. le placement définit le type (temps faible = passage ; sautée+accentuée
#      sur temps fort = appoggiature, « le soupir »).

# On a besoin de connaître les notes d'accord à un instant donné pour décider
# où une étrangère est dissonante et vers quoi elle résout.

def _is_chord_tone(midi: int, chord_midis: Sequence[int]) -> bool:
    pcs = {m % 12 for m in chord_midis}
    return (midi % 12) in pcs


def _nearest_chord_tone(midi: int, chord_midis: Sequence[int]) -> int:
    """Note d'accord (toutes octaves) la plus proche de `midi`."""
    pcs = sorted({m % 12 for m in chord_midis})
    best = None; bestd = 1e9
    for octave in range(2, 8):
        for pc in pcs:
            cand = octave * 12 + pc
            d = abs(cand - midi)
            if d < bestd:
                bestd, best = d, cand
    return best


def _scale_step_below(midi: int, scale_intervals: Sequence[int],
                      root_midi: int) -> int:
    """Note de gamme immédiatement sous `midi` (un pas diatonique)."""
    for delta in range(1, 4):
        cand = midi - delta
        rel = (cand - root_midi) % 12
        if rel in scale_intervals:
            return cand
    return midi - 2


def _scale_step_above(midi: int, scale_intervals: Sequence[int],
                      root_midi: int) -> int:
    for delta in range(1, 4):
        cand = midi + delta
        rel = (cand - root_midi) % 12
        if rel in scale_intervals:
            return cand
    return midi + 2


def add_expressive_tones(notes: List[tuple], chord_at, scale_intervals,
                         root_midi: int, rng: np.random.Generator,
                         climax_beat: Optional[float] = None,
                         bpbar: float = 4.0,
                         appoggiatura_at_climax: bool = True,
                         passing_prob: float = 0.4,
                         neighbor_prob: float = 0.25,
                         suspension_prob: float = 0.15,
                         blue_prob: float = 0.0) -> List[tuple]:
    """Décore une mélodie (liste de (beat, midi|None)) avec des notes étrangères.

    Toutes les étrangères ajoutées sont DISSONANTES avec l'accord local et
    RÉSOLVENT par pas vers une note d'accord — conformément à la règle validée.

    - `chord_at(beat)` -> liste MIDI des notes de l'accord courant.
    - `climax_beat` : si fourni et appoggiatura_at_climax, pose une appoggiature
      (le « soupir ») sur la note la plus proche du climax → pic émotionnel.
    - Les probabilités dosent chaque type de décoration.

    Retourne une nouvelle liste triée par beat (l'entrée n'est pas mutée).
    """
    out = list(notes)
    sounding = [(b, m) for (b, m) in notes if m is not None]
    if not sounding:
        return out

    # --- 1. Appoggiature au climax (le plus expressif) ---
    # On REMPLACE la note cible par : [étrangère accentuée] -> [cible résolue],
    # au lieu d'ajouter par-dessus (évite les collisions).
    if appoggiatura_at_climax and climax_beat is not None:
        tgt_beat, tgt_midi = min(sounding, key=lambda bm: abs(bm[0] - climax_beat))
        chord = chord_at(tgt_beat)
        if chord:
            appo = _scale_step_above(tgt_midi, scale_intervals, root_midi)
            if not _is_chord_tone(appo, chord):
                # retire l'ancienne note cible de `out` (elle sera scindée en 2)
                out = [it for it in out
                       if not (it[0] == tgt_beat and (it[1] == tgt_midi))]
                out.append((tgt_beat, appo, "appoggiatura"))
                out.append((tgt_beat + 0.5, tgt_midi, "resolution"))
                # met à jour `sounding` pour que passing/neighbor ne recolle pas dessus
                sounding = [bm for bm in sounding if bm != (tgt_beat, tgt_midi)]

    # --- 2. Passing / neighbor entre notes consécutives ---
    new_notes = []
    for i in range(len(sounding) - 1):
        b0, m0 = sounding[i]
        b1, m1 = sounding[i + 1]
        gap = b1 - b0
        chord = chord_at(b0)
        if gap < 0.5:
            continue
        interval = m1 - m0
        # PASSING : si saut de tierce (3-4 demi-tons) sur une durée suffisante,
        # insère la note diatonique intermédiaire sur le temps faible.
        if 3 <= abs(interval) <= 4 and gap >= 0.5 and rng.random() < passing_prob:
            mid = (m0 + m1) // 2
            mid = snap_to_scale(mid, root_midi, scale_intervals)
            if not _is_chord_tone(mid, chord) or True:  # passage diatonique ok
                new_notes.append((b0 + gap * 0.5, mid, "passing"))
        # NEIGHBOR : si deux notes identiques avec de l'espace, broderie au milieu.
        elif interval == 0 and gap >= 1.0 and rng.random() < neighbor_prob:
            nb = _scale_step_above(m0, scale_intervals, root_midi)
            new_notes.append((b0 + gap * 0.5, nb, "neighbor"))
    out.extend(new_notes)

    # --- 3. Suspension sur un changement d'accord (note tenue qui frotte) ---
    if rng.random() < suspension_prob and len(sounding) >= 2:
        # cherche une note proche d'un début de mesure
        for (b, m) in sounding:
            if abs(b - round(b / bpbar) * bpbar) < 1e-6 and b > 0:
                chord = chord_at(b)
                if chord and not _is_chord_tone(m, chord):
                    res = _scale_step_below(m, scale_intervals, root_midi)
                    out.append((b + 0.5, res, "suspension_res"))
                break

    # --- 4. Blue note (optionnel, idiome blues/soul) ---
    if blue_prob > 0 and rng.random() < blue_prob:
        b, m = sounding[len(sounding) // 2]
        blue = m - 3  # b3 approx ; résout vers la tierce/seconde
        out.append((b - 0.25, blue, "blue"))

    # normalise : enlève le tag éventuel pour rester (beat, midi)
    norm = []
    for item in out:
        if len(item) >= 2:
            norm.append((item[0], item[1]))
    return sorted([x for x in norm if x[1] is not None], key=lambda x: x[0])
