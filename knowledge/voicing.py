"""
voicing.py — Voice leading : enchaîner les accords en bougeant peu les voix.

Pourquoi
--------
Empiler chaque accord en position fondamentale brute (root, 3, 5, 7 toujours
dans cet ordre) fait *sauter toutes les voix en bloc* à chaque changement. À
l'oreille : plaqué, brutal, « faux » même quand l'accord est correct. Les vraies
progressions gardent les **notes communes** et bougent chaque voix de la plus
petite distance possible (P3 appliqué à l'harmonie).

Ce module prend une suite d'accords (ensembles de classes de hauteur) et produit
des **voicings** proches les uns des autres.
"""

from __future__ import annotations

from typing import List, Sequence
import itertools


def _voicing_candidates(pcs: Sequence[int], low: int, high: int) -> List[List[int]]:
    """Toutes les façons de placer les classes de hauteur `pcs` dans [low,high],
    une octave par classe, triées. (petit espace de recherche, ok)."""
    options = []
    for pc in pcs:
        notes = [m for m in range(low, high + 1) if m % 12 == pc % 12]
        options.append(notes)
    return [sorted(c) for c in itertools.product(*options)]


def _distance(a: Sequence[int], b: Sequence[int]) -> int:
    """Coût de mouvement entre deux voicings de même taille (somme des |Δ|)."""
    return sum(abs(x - y) for x, y in zip(sorted(a), sorted(b)))


def lead_voicings(chords_pcs: List[Sequence[int]], first_voicing: List[int],
                  low: int = 55, high: int = 76) -> List[List[int]]:
    """Voice-leade une suite d'accords à partir d'un premier voicing donné.

    chords_pcs : liste d'accords, chacun = liste de notes MIDI ou de classes.
    Retourne une liste de voicings (listes MIDI) chacun proche du précédent.
    """
    result = [sorted(first_voicing)]
    for pcs in chords_pcs[1:]:
        cands = _voicing_candidates([p % 12 for p in pcs], low, high)
        prev = result[-1]
        # choisit le voicing le plus proche du précédent (note commune gardée)
        best = min(cands, key=lambda c: _distance(c, prev))
        result.append(best)
    return result


def closest_voicing(pcs: Sequence[int], prev: Sequence[int],
                    low: int = 55, high: int = 76) -> List[int]:
    """Un seul accord : voicing le plus proche de `prev`."""
    cands = _voicing_candidates([p % 12 for p in pcs], low, high)
    return min(cands, key=lambda c: _distance(c, prev))


def initial_voicing(pcs: Sequence[int], center: int = 64) -> List[int]:
    """Voicing de départ centré autour de `center` (≈ E4), en position serrée."""
    notes = sorted(p % 12 for p in pcs)
    out = []
    base = center - 6
    for pc in notes:
        m = base + ((pc - base) % 12)
        out.append(m)
    return sorted(out)
