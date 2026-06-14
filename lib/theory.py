"""
theory.py — Théorie musicale calculable pour la librairie "music-by-code".

Intervalles, gammes, accords, progressions diatoniques. Tout est exprimé en
demi-tons et numéros MIDI pour brancher directement sur synth.py.

Source de vérité conceptuelle : music_theory_reference.md (enrichi par recherche).
"""

from __future__ import annotations

from typing import List

# ---------------------------------------------------------------------------
# Intervalles (demi-tons)
# ---------------------------------------------------------------------------

INTERVALS = {
    "P1": 0, "m2": 1, "M2": 2, "m3": 3, "M3": 4, "P4": 5,
    "TT": 6, "P5": 7, "m6": 8, "M6": 9, "m7": 10, "M7": 11, "P8": 12,
}

# ---------------------------------------------------------------------------
# Gammes (intervalles depuis la tonique)
# ---------------------------------------------------------------------------

SCALES = {
    "major":            [0, 2, 4, 5, 7, 9, 11],
    "ionian":           [0, 2, 4, 5, 7, 9, 11],
    "natural_minor":    [0, 2, 3, 5, 7, 8, 10],
    "aeolian":          [0, 2, 3, 5, 7, 8, 10],
    "dorian":           [0, 2, 3, 5, 7, 9, 10],
    "phrygian":         [0, 1, 3, 5, 7, 8, 10],
    "lydian":           [0, 2, 4, 6, 7, 9, 11],
    "mixolydian":       [0, 2, 4, 5, 7, 9, 10],
    "locrian":          [0, 1, 3, 5, 6, 8, 10],
    "minor_pentatonic": [0, 3, 5, 7, 10],
    "major_pentatonic": [0, 2, 4, 7, 9],
    "blues":            [0, 3, 5, 6, 7, 10],
    "whole_tone":       [0, 2, 4, 6, 8, 10],
    "harmonic_minor":   [0, 2, 3, 5, 7, 8, 11],
    "melodic_minor":    [0, 2, 3, 5, 7, 9, 11],
    "chromatic":        list(range(12)),
}

# ---------------------------------------------------------------------------
# Accords (intervalles depuis la fondamentale)
# ---------------------------------------------------------------------------

CHORDS = {
    "maj":   [0, 4, 7],
    "min":   [0, 3, 7],
    "dim":   [0, 3, 6],
    "aug":   [0, 4, 8],
    "sus2":  [0, 2, 7],
    "sus4":  [0, 5, 7],
    "maj7":  [0, 4, 7, 11],
    "min7":  [0, 3, 7, 10],
    "dom7":  [0, 4, 7, 10],
    "dim7":  [0, 3, 6, 9],
    "m7b5":  [0, 3, 6, 10],
    "min9":  [0, 3, 7, 10, 14],
    "maj9":  [0, 4, 7, 11, 14],
    "add9":  [0, 4, 7, 14],
    "6":     [0, 4, 7, 9],
    "min6":  [0, 3, 7, 9],
}

# Qualités diatoniques par degré
MAJOR_DIATONIC = ["maj", "min", "min", "maj", "maj", "min", "dim"]
MINOR_DIATONIC = ["min", "dim", "maj", "min", "min", "maj", "maj"]
MAJOR_DIATONIC_7 = ["maj7", "min7", "min7", "maj7", "dom7", "min7", "m7b5"]
MINOR_DIATONIC_7 = ["min7", "m7b5", "maj7", "min7", "min7", "maj7", "dom7"]

# Chiffrage romain -> index de degré (0-based)
_ROMAN = {"i": 0, "ii": 1, "iii": 2, "iv": 3, "v": 4, "vi": 5, "vii": 6}


def scale(root_midi: int, name: str = "major", octaves: int = 1) -> List[int]:
    """Retourne les notes MIDI d'une gamme sur `octaves` octaves (tonique incluse en haut)."""
    steps = SCALES[name]
    out = []
    for o in range(octaves):
        out += [root_midi + 12 * o + s for s in steps]
    out.append(root_midi + 12 * octaves)
    return out


def chord(root_midi: int, quality: str = "maj") -> List[int]:
    """Notes MIDI d'un accord donné par sa fondamentale et sa qualité."""
    return [root_midi + i for i in CHORDS[quality]]


def diatonic_chord(root_midi: int, degree: int, key: str = "major",
                   sevenths: bool = False) -> List[int]:
    """Accord diatonique du `degree` (1-7) dans la tonalité.

    Construit l'accord sur la note de gamme correspondante, avec la qualité
    diatonique correcte pour la tonalité majeure ou mineure naturelle.
    """
    scale_name = "major" if key == "major" else "natural_minor"
    notes = SCALES[scale_name]
    idx = degree - 1
    chord_root = root_midi + notes[idx % 7] + 12 * (idx // 7)
    if key == "major":
        qual = (MAJOR_DIATONIC_7 if sevenths else MAJOR_DIATONIC)[idx % 7]
    else:
        qual = (MINOR_DIATONIC_7 if sevenths else MINOR_DIATONIC)[idx % 7]
    return chord(chord_root, qual)


def progression(root_midi: int, romans: List[str], key: str = "major",
                sevenths: bool = False) -> List[List[int]]:
    """Convertit une suite de chiffrages romains en liste d'accords MIDI.

    Exemple : progression(60, ["I","V","vi","IV"]) -> 4 accords en Do majeur.
    Majuscule/minuscule du chiffrage est ignorée (la qualité vient du degré
    diatonique). Pour forcer une qualité, utiliser chord() directement.
    """
    out = []
    for r in romans:
        deg = _ROMAN[r.lower().rstrip("0123456789°+")]
        out.append(diatonic_chord(root_midi, deg + 1, key, sevenths))
    return out
