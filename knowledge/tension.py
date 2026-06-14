"""
tension.py — Tension contrôlée (11e principe candidat) pilotée par décision.

Idée centrale
-------------
Le système actuel ne produit jamais de dissonance : il est juste par
construction (degrés de gamme, ancrage harmonique). C'est correct mais « sage ».
La grande musique respire par des **tensions volontaires** qui se **résolvent** :
suspensions, dominantes secondaires, emprunts modaux, notes bleues, retards.

On NE veut PAS du random ici — la tension mal placée sonne juste fausse. C'est un
**choix musical contextuel** : exactement le genre de décision qu'un LLM
(ou, pour ce premier tour, l'assistant jouant ce rôle) peut prendre en
comprenant l'harmonie. Le LLM ne produit pas d'audio : il produit une
**TensionSpec** (JSON) que ce module applique au Song.

Le contrat tension → résolution
--------------------------------
Toute tension a deux temps : un moment **instable** (T) puis un **retour au
repos** (R) attendu par l'oreille. Une tension sans résolution = juste une
fausse note. Chaque `TensionEvent` encode donc *où* la tension est posée et
*comment* elle résout.

Vocabulaire (ce qu'un LLM peut décider)
---------------------------------------
- "suspension"        : remplace la tierce d'un accord par la 4te (sus4) puis
                        résout vers la 3ce (sus4 → 3). Classique, doux.
- "secondary_dominant": insère un V7 de l'accord cible avant lui (V7/x → x).
                        Crée un appel fort vers la cible.
- "modal_borrow"      : emprunte un accord au mode parallèle (ex bVI, bVII, iv
                        en majeur). Couleur douce-amère.
- "approach_note"     : note chromatique d'approche (½ ton sous/sur une note
                        d'accord) sur temps faible, résolvant sur le temps fort.
- "blue_note"         : b3 / b5 / b7 ajoutée brièvement puis résolue par pas
                        (idiome blues/soul).
- "anticipation"      : jouer une note de l'accord SUIVANT légèrement avant qu'il
                        n'arrive (pousse en avant).
- "retard"            : au contraire, retenir une note de l'accord PRÉCÉDENT sur
                        le début du nouvel accord, puis résoudre (suspension par
                        le haut).

Chacun applique un changement LOCAL et BORNÉ, toujours suivi d'une résolution.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
import theory  # noqa: E402
from song import Note  # noqa: E402


# ---------------------------------------------------------------------------
# La spec produite par le "compositeur" (LLM ou assistant)
# ---------------------------------------------------------------------------

@dataclass
class TensionEvent:
    """Une décision de tension localisée.

    type      : un des verbes du vocabulaire ci-dessus.
    bar       : mesure (0-based) où la tension est posée.
    strength  : 0..1, intensité/probabilité d'application (pour doser).
    params    : paramètres spécifiques au type (ex {"to_degree": 1}).
    note      : commentaire libre du compositeur (pourquoi ce choix).
    """
    type: str
    bar: int
    strength: float = 1.0
    params: Dict[str, Any] = field(default_factory=dict)
    note: str = ""

    def to_dict(self): return asdict(self)


@dataclass
class TensionSpec:
    """L'ensemble des décisions de tension pour un morceau."""
    key: str = "C"
    scale: str = "major"
    root_midi: int = 60
    events: List[TensionEvent] = field(default_factory=list)
    rationale: str = ""   # explication globale du compositeur

    def to_dict(self):
        return {"key": self.key, "scale": self.scale, "root_midi": self.root_midi,
                "rationale": self.rationale,
                "events": [e.to_dict() for e in self.events]}

    @staticmethod
    def from_dict(d: dict) -> "TensionSpec":
        return TensionSpec(
            key=d.get("key", "C"), scale=d.get("scale", "major"),
            root_midi=d.get("root_midi", 60), rationale=d.get("rationale", ""),
            events=[TensionEvent(**e) for e in d.get("events", [])])


# ---------------------------------------------------------------------------
# Application des tensions à une grille d'accords (par mesure)
# ---------------------------------------------------------------------------

def secondary_dominant_of(target_root_midi: int) -> List[int]:
    """V7 de la cible = dom7 construit une quinte AU-DESSUS de la cible."""
    v_root = target_root_midi + 7
    return theory.chord(v_root, "dom7")


def apply_to_chords(chords_per_bar: List[List[int]],
                    spec: TensionSpec) -> List[Dict[str, Any]]:
    """Transforme une grille d'accords (liste de listes MIDI, 1 par mesure) en
    une grille « enrichie » où chaque mesure peut être scindée en sous-accords
    (pour les suspensions sus4→3, V7 secondaire, etc.).

    Retourne une liste, 1 entrée par mesure :
        {"segments": [(beat_offset, [midi...]), ...], "label": "..."}
    beat_offset est relatif au début de la mesure (en noires).
    """
    out = []
    by_bar = {e.bar: e for e in spec.events
              if e.type in ("suspension", "secondary_dominant", "modal_borrow", "retard")}
    for bar, base_chord in enumerate(chords_per_bar):
        ev = by_bar.get(bar)
        if ev is None:
            out.append({"segments": [(0.0, base_chord)], "label": "base"})
            continue
        out.append(_apply_chord_event(bar, base_chord, chords_per_bar, ev))
    return out


def _apply_chord_event(bar, base_chord, grid, ev):
    root = base_chord[0]
    if ev.type == "suspension":
        # sus4 sur la 1re moitié, accord normal (résolution 4→3) sur la 2e
        sus = theory.chord(root, "sus4")
        # garde la 7e si présente
        if len(base_chord) >= 4:
            sus = sus + [base_chord[3]]
        return {"segments": [(0.0, sus), (2.0, base_chord)],
                "label": f"sus4->3 (bar{bar})"}

    if ev.type == "secondary_dominant":
        # V7/next sur la 2e moitié de CETTE mesure, menant à l'accord suivant
        nxt = grid[(bar + 1) % len(grid)]
        secdom = secondary_dominant_of(nxt[0])
        return {"segments": [(0.0, base_chord), (2.0, secdom)],
                "label": f"V7/next (bar{bar})"}

    if ev.type == "modal_borrow":
        # emprunte un accord majeur sur un degré abaissé (bVI/bVII) : couleur
        deg = ev.params.get("borrow", "bVI")
        offs = {"bVI": 8, "bVII": 10, "iv": 5}
        semis = offs.get(deg, 8)
        qual = "maj" if deg in ("bVI", "bVII") else "min"
        borrowed = theory.chord(root + semis - (root - grid[0][0]), qual)
        # plus simple : construit sur la tonique du morceau
        tonic = grid[0][0]
        borrowed = theory.chord(tonic + semis, qual)
        return {"segments": [(0.0, borrowed)], "label": f"borrow {deg} (bar{bar})"}

    if ev.type == "retard":
        # retient la note de tête de l'accord PRÉCÉDENT au début, puis résout
        prev = grid[(bar - 1) % len(grid)]
        held = prev[1] if len(prev) > 1 else prev[0]   # tierce précédente
        susp = [base_chord[0], held] + base_chord[2:]
        return {"segments": [(0.0, susp), (1.0, base_chord)],
                "label": f"retard (bar{bar})"}

    return {"segments": [(0.0, base_chord)], "label": "base"}


# ---------------------------------------------------------------------------
# Tensions mélodiques : approach notes & blue notes
# ---------------------------------------------------------------------------

def decorate_melody(notes: List[Note], spec: TensionSpec,
                    bpbar: float = 4.0) -> List[Note]:
    """Ajoute des notes de tension mélodiques (approach/blue) selon la spec.

    Insère une note chromatique courte AVANT une note cible, résolvant dessus.
    Ne touche qu'aux notes situées dans les mesures ciblées.
    """
    mel_events = [e for e in spec.events if e.type in ("approach_note", "blue_note")]
    if not mel_events:
        return notes
    extra = []
    for ev in mel_events:
        bar_start = ev.bar * bpbar
        bar_end = bar_start + bpbar
        targets = [n for n in notes if bar_start <= n.start < bar_end]
        if not targets:
            continue
        # choisit la note cible la plus proche du milieu de la mesure
        tgt = min(targets, key=lambda n: abs(n.start - (bar_start + bpbar / 2)))
        if ev.type == "approach_note":
            # ½ ton sous la cible, juste avant, courte
            approach_pitch = tgt.pitch - 1
            dur = min(0.25, tgt.dur * 0.5)
            extra.append(Note(approach_pitch, max(bar_start, tgt.start - dur),
                              dur, tgt.vel * 0.8))
        elif ev.type == "blue_note":
            # b3 ou b5 brève posée puis la cible résout par pas
            blue = tgt.pitch - 1  # demi-ton sous = approche bluesy
            dur = min(0.3, tgt.dur * 0.6)
            extra.append(Note(blue, max(bar_start, tgt.start - dur),
                              dur, tgt.vel * 0.85))
    return sorted(notes + extra, key=lambda n: n.start)
