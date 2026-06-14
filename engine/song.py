"""
song.py — Format de projet musical éditable et multipiste.

Philosophie
-----------
Un morceau n'est PAS un spectrogramme monolithique. C'est un **arbre d'objets
éditables** :

    Song
    ├── meta (tempo, tonalité, signature, sections)
    └── tracks[]
        ├── instrument  (type + paramètres : synthé, sampler, drumkit…)
        ├── events[]    (Note symbolique  OU  Clip audio)
        ├── fx[]        (chaîne d'effets : eq, reverb, delay, compresseur…)
        ├── automation[](courbes de paramètres dans le temps)
        └── gain / pan / mute / solo

Tout est sérialisable en JSON. On peut donc : changer le son du kick, retirer la
piste de chant, déplacer une note, ajouter une reverb — **sans rien régénérer
d'autre**. Le renderer (engine/render.py) parcourt cet arbre et produit un WAV.

Le temps musical est exprimé en **beats** (noires), indépendamment du tempo.
La conversion beats→secondes→échantillons se fait au rendu :
    secondes = beats * 60 / tempo
    échantillons = secondes * SR

C'est volontairement low-tech (dataclasses + dict) pour rester 100% reproductible
et inspectable, sans dépendance externe.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Union


# ---------------------------------------------------------------------------
# Événements : ce qui se passe sur une piste
# ---------------------------------------------------------------------------

@dataclass
class Note:
    """Une note symbolique. Temps en beats, hauteur en MIDI, vélocité [0,1]."""
    pitch: int            # numéro MIDI (60 = C4)
    start: float          # début en beats depuis le début du morceau
    dur: float            # durée en beats
    vel: float = 0.8      # vélocité / intensité [0,1]
    kind: str = "note"    # discriminant pour la sérialisation

    def to_dict(self) -> dict:
        return {"kind": "note", "pitch": self.pitch, "start": self.start,
                "dur": self.dur, "vel": self.vel}


@dataclass
class Clip:
    """Un extrait audio (sample/boucle/voix) posé sur la timeline.

    `sample` est un chemin relatif au projet. `offset`/`length` (en secondes)
    permettent de ne jouer qu'une portion du fichier. Un clip reste éditable :
    on peut le déplacer, le couper, le regagner, sans toucher au reste.
    """
    sample: str           # chemin du fichier audio
    start: float          # début en beats
    gain: float = 1.0     # gain linéaire appliqué au clip
    offset: float = 0.0   # début de lecture dans le fichier (secondes)
    length: Optional[float] = None  # durée à lire (s) ; None = tout le fichier
    pitch_shift: float = 0.0         # transposition en demi-tons (resample)
    kind: str = "clip"

    def to_dict(self) -> dict:
        return {"kind": "clip", "sample": self.sample, "start": self.start,
                "gain": self.gain, "offset": self.offset, "length": self.length,
                "pitch_shift": self.pitch_shift}


Event = Union[Note, Clip]


def _event_from_dict(d: dict) -> Event:
    if d.get("kind") == "clip":
        return Clip(sample=d["sample"], start=d["start"], gain=d.get("gain", 1.0),
                    offset=d.get("offset", 0.0), length=d.get("length"),
                    pitch_shift=d.get("pitch_shift", 0.0))
    return Note(pitch=d["pitch"], start=d["start"], dur=d["dur"],
                vel=d.get("vel", 0.8))


# ---------------------------------------------------------------------------
# Effets & automation
# ---------------------------------------------------------------------------

@dataclass
class FX:
    """Un effet dans la chaîne d'une piste. `type` choisit l'algo, `params` le règle.

    Ex : FX("reverb", {"room": 0.8, "mix": 0.3})
         FX("eq", {"highpass": 200, "lowshelf_db": -3, "lowshelf_hz": 250})
         FX("delay", {"time_beats": 0.75, "feedback": 0.4, "mix": 0.25})
    """
    type: str
    params: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"type": self.type, "params": self.params}


@dataclass
class Automation:
    """Courbe d'automation d'un paramètre (ex: cutoff d'un filtre) dans le temps.

    `points` = liste de (beat, valeur), interpolée linéairement au rendu.
    `target` désigne ce qui est automatisé, ex "instrument.cutoff" ou "gain".
    """
    target: str
    points: List[List[float]] = field(default_factory=list)  # [[beat, val], ...]

    def to_dict(self) -> dict:
        return {"target": self.target, "points": self.points}


# ---------------------------------------------------------------------------
# Piste & morceau
# ---------------------------------------------------------------------------

@dataclass
class Track:
    """Une piste = un instrument + ses événements + sa chaîne d'effets."""
    name: str
    instrument: Dict[str, Any] = field(default_factory=lambda: {"type": "synth"})
    events: List[Event] = field(default_factory=list)
    fx: List[FX] = field(default_factory=list)
    automation: List[Automation] = field(default_factory=list)
    gain: float = 1.0     # gain linéaire de la piste
    pan: float = 0.0      # -1 gauche … +1 droite
    mute: bool = False
    solo: bool = False

    # --- helpers d'édition ---
    def add(self, *events: Event) -> "Track":
        self.events.extend(events); return self

    def add_fx(self, *effects: FX) -> "Track":
        self.fx.extend(effects); return self

    def to_dict(self) -> dict:
        return {
            "name": self.name, "instrument": self.instrument,
            "events": [e.to_dict() for e in self.events],
            "fx": [f.to_dict() for f in self.fx],
            "automation": [a.to_dict() for a in self.automation],
            "gain": self.gain, "pan": self.pan,
            "mute": self.mute, "solo": self.solo,
        }

    @staticmethod
    def from_dict(d: dict) -> "Track":
        return Track(
            name=d["name"], instrument=d.get("instrument", {"type": "synth"}),
            events=[_event_from_dict(e) for e in d.get("events", [])],
            fx=[FX(f["type"], f.get("params", {})) for f in d.get("fx", [])],
            automation=[Automation(a["target"], a.get("points", []))
                        for a in d.get("automation", [])],
            gain=d.get("gain", 1.0), pan=d.get("pan", 0.0),
            mute=d.get("mute", False), solo=d.get("solo", False),
        )


@dataclass
class Section:
    """Un segment structurel (intro, couplet, refrain…) repéré en beats."""
    name: str
    start: float          # beat de début
    length: float         # longueur en beats

    def to_dict(self) -> dict:
        return {"name": self.name, "start": self.start, "length": self.length}


@dataclass
class Song:
    """Le morceau complet. Source de vérité éditable, rendable en WAV."""
    tempo: float = 120.0          # BPM (noires par minute)
    key: str = "C"                # tonique
    scale: str = "major"          # mode/gamme
    time_sig: List[int] = field(default_factory=lambda: [4, 4])
    tracks: List[Track] = field(default_factory=list)
    sections: List[Section] = field(default_factory=list)
    master_fx: List[FX] = field(default_factory=list)
    name: str = "untitled"

    # --- conversions temps ---
    def beats_to_sec(self, beats: float) -> float:
        return beats * 60.0 / self.tempo

    @property
    def beats_per_bar(self) -> float:
        num, den = self.time_sig
        return num * (4.0 / den)   # en noires

    # --- édition ---
    def add_track(self, track: Track) -> Track:
        self.tracks.append(track); return track

    def track(self, name: str) -> Optional[Track]:
        return next((t for t in self.tracks if t.name == name), None)

    def total_beats(self) -> float:
        """Dernier beat occupé par un événement (pour dimensionner le rendu)."""
        end = 0.0
        for t in self.tracks:
            for e in t.events:
                if isinstance(e, Note):
                    end = max(end, e.start + e.dur)
                else:  # Clip : durée inconnue en beats, on prend au moins start+1
                    end = max(end, e.start + 1.0)
        for s in self.sections:
            end = max(end, s.start + s.length)
        return end

    # --- sérialisation ---
    def to_dict(self) -> dict:
        return {
            "name": self.name, "tempo": self.tempo, "key": self.key,
            "scale": self.scale, "time_sig": self.time_sig,
            "tracks": [t.to_dict() for t in self.tracks],
            "sections": [s.to_dict() for s in self.sections],
            "master_fx": [f.to_dict() for f in self.master_fx],
        }

    def save(self, path: str) -> str:
        import os
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)
        return path

    @staticmethod
    def from_dict(d: dict) -> "Song":
        return Song(
            name=d.get("name", "untitled"), tempo=d.get("tempo", 120.0),
            key=d.get("key", "C"), scale=d.get("scale", "major"),
            time_sig=d.get("time_sig", [4, 4]),
            tracks=[Track.from_dict(t) for t in d.get("tracks", [])],
            sections=[Section(s["name"], s["start"], s["length"])
                      for s in d.get("sections", [])],
            master_fx=[FX(f["type"], f.get("params", {}))
                       for f in d.get("master_fx", [])],
        )

    @staticmethod
    def load(path: str) -> "Song":
        with open(path) as f:
            return Song.from_dict(json.load(f))
