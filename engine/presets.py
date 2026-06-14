"""
presets.py — Registre d'instruments nommés (catalogue de sons qui sonnent bien).

Deux familles :
  1. SAMPLES (CC0) : instruments multi-échantillonnés à partir de vrais samples
     (piano Steinway, Rhodes, glockenspiel, harpe, sax... via VCSL ; drums TR-808).
     Réalisme maximal. type "multisample" / "drumkit_samples".
  2. SYNTHÉS RICHES : presets de synthèse soignés (couches, détune, filtrage
     anti-criard) pour ce qui n'existe pas en sample ou pour le côté électronique.

L'agent pioche un preset par NOM (get_preset) et peut ensuite l'ajuster. C'est le
"catalogue + customisation" : des sons de base solides, modifiables.

Note de qualité : les samples sont déjà mixés/EQ par nature → ils sonnent
"finis". Les synthés passent par le mastering auto (anti-criard). On privilégie
les samples pour les instruments acoustiques.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

_SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "..", "samples")


def _zones(instr_prefix: str, notes: Dict[str, int]) -> List[list]:
    """Construit les zones [chemin, midi_ref] pour les samples présents."""
    out = []
    for fname, midi in notes.items():
        p = os.path.join("instruments", fname)
        if os.path.exists(os.path.join(_SAMPLES_DIR, p)):
            out.append([p, midi])
    return out


# Notes MIDI : C2=36 C3=48 C4=60 C5=72 C6=84 ; A2=45 A4=69 ; G2=43 G4=67 ; D2=38
_SAMPLE_INSTRUMENTS = {
    "piano": {"type": "multisample", "release": 0.3, "sustain": True,
              "zones_src": {"piano_c3.wav": 48, "piano_c4.wav": 60, "piano_c5.wav": 72}},
    "rhodes": {"type": "multisample", "release": 0.25, "sustain": True, "amp": 1.1,
               "zones_src": {"epiano_c3.wav": 48, "epiano_c4.wav": 60, "epiano_c5.wav": 72}},
    "glockenspiel": {"type": "multisample", "release": 0.4, "sustain": False,
                     "zones_src": {"glockenspiel_g4.wav": 67, "glockenspiel_c5.wav": 72, "glockenspiel_c6.wav": 84}},
    "vibraphone": {"type": "multisample", "release": 0.5, "sustain": True,
                   "zones_src": {"vibraphone_c3.wav": 48, "vibraphone_c5.wav": 72}},
    "tubular_bells": {"type": "multisample", "release": 0.8, "sustain": False,
                      "zones_src": {"tubularbell_c3.wav": 48, "tubularbell_c4.wav": 60}},
    "marimba": {"type": "multisample", "release": 0.2, "sustain": False,
                "zones_src": {"marimba_c2.wav": 36, "marimba_c4.wav": 60}},
    "harp": {"type": "multisample", "release": 0.4, "sustain": True,
             "zones_src": {"harp_a2.wav": 45, "harp_a4.wav": 69}},
    "strings_bowed": {"type": "multisample", "release": 0.3, "sustain": True, "amp": 1.0,
                      "zones_src": {"bowedstring_c4.wav": 60, "bowedstring_c5.wav": 72}},
    "guitar": {"type": "multisample", "release": 0.25, "sustain": True,
               "zones_src": {"strumstick_d2.wav": 38, "strumstick_g2.wav": 43}},
    "recorder": {"type": "multisample", "release": 0.15, "sustain": True,
                 "zones_src": {"recorder_c4.wav": 60, "recorder_c5.wav": 72, "recorder_c6.wav": 84}},
    "sax": {"type": "multisample", "release": 0.2, "sustain": True,
            "zones_src": {"tenorsax_c2.wav": 36, "tenorsax_c3.wav": 48, "tenorsax_c4.wav": 60}},
    "psaltery": {"type": "multisample", "release": 0.3, "sustain": True,
                 "zones_src": {"psaltery_pluck_c4.wav": 60}},
    # --- cordes orchestrales (Iowa MIS, domaine public) ---
    "violin": {"type": "multisample", "release": 0.25, "sustain": True, "amp": 1.0,
               "zones_src": {"violin_c4.wav": 60, "violin_g4.wav": 67, "violin_c5.wav": 72}},
    "viola": {"type": "multisample", "release": 0.25, "sustain": True, "amp": 1.0,
              "zones_src": {"viola_c3.wav": 48, "viola_c4.wav": 60}},
    "cello": {"type": "multisample", "release": 0.3, "sustain": True, "amp": 1.0,
              "zones_src": {"cello_c2.wav": 36, "cello_c3.wav": 48, "cello_c4.wav": 60}},
    "contrabass": {"type": "multisample", "release": 0.3, "sustain": True, "amp": 1.0,
                   "zones_src": {"bass_acoustic_c1.wav": 24, "bass_acoustic_c2.wav": 36}},
    # --- guitares & basse (FreePats CC0) ---
    "guitar_acoustic": {"type": "multisample", "release": 0.25, "sustain": True,
                        "zones_src": {"guitar_acoustic_c2.wav": 36, "guitar_acoustic_c3.wav": 48,
                                      "guitar_acoustic_c4.wav": 60, "guitar_acoustic_c5.wav": 72}},
    "guitar_electric": {"type": "multisample", "release": 0.3, "sustain": True,
                        "zones_src": {"guitar_elec_c2.wav": 36, "guitar_elec_c3.wav": 48,
                                      "guitar_elec_g3.wav": 55, "guitar_elec_c5.wav": 72}},
    "bass_electric": {"type": "multisample", "release": 0.2, "sustain": True, "amp": 1.0,
                      "zones_src": {"bass_elec_e1.wav": 28, "bass_elec_g1.wav": 31, "bass_elec_c2.wav": 36}},
    # --- orgue (VSCO2 CE, CC0) ---
    "organ": {"type": "multisample", "release": 0.1, "sustain": True, "amp": 0.9,
              "zones_src": {"organ_c3.wav": 48, "organ_c4.wav": 60, "organ_c5.wav": 72}},
}

# Kit de batterie à partir des samples 808 CC0
_DRUMKIT_808 = {
    "type": "drumkit_samples", "amp": 1.0,
    "map": {
        36: "drums/kick_808_01.wav", 35: "drums/kick_808_02.wav",
        38: "drums/snare_808_01.wav", 40: "drums/snare_808_02.wav",
        39: "drums/clap_808_01.wav",
        42: "drums/hat_closed_808_01.wav", 46: "drums/hat_open_808_01.wav",
        37: "drums/rimshot_808_01.wav",
        41: "drums/tom_low_808_01.wav", 45: "drums/tom_mid_808_01.wav",
        48: "drums/tom_high_808_01.wav",
    },
}

# Synthés riches (code pur) — pour l'électronique et ce qui manque en sample.
_SYNTH_PRESETS = {
    "analog_bass": {"type": "synth", "wave": "saw", "cutoff": 600, "q": 1.2,
                    "a": 0.005, "d": 0.18, "s": 0.7, "r": 0.12, "amp": 0.85},
    "sub_bass": {"type": "fm", "ratio": 1.0, "index": 0.6, "index_decay": 0.5,
                 "a": 0.005, "d": 0.2, "s": 0.85, "r": 0.12, "amp": 0.9},
    "808_bass": {"type": "808", "glide": 5, "glide_time": 0.07, "decay": 1.6,
                 "drive": 1.6, "amp": 0.9},
    "warm_pad": {"type": "synth", "wave": "saw", "cutoff": 1400, "q": 0.7,
                 "voices": 4, "detune": 12, "a": 0.5, "d": 0.7, "s": 0.7, "r": 1.0, "amp": 0.28},
    "soft_pad": {"type": "synth", "wave": "triangle", "cutoff": 1800, "q": 0.7,
                 "voices": 3, "detune": 8, "a": 0.6, "d": 0.6, "s": 0.6, "r": 1.2, "amp": 0.3},
    "pluck_synth": {"type": "synth", "wave": "saw", "cutoff": 2200, "q": 1.5,
                    "a": 0.002, "d": 0.15, "s": 0.0, "r": 0.1, "amp": 0.5},
    "lead_square": {"type": "synth", "wave": "square", "cutoff": 2400, "q": 0.9,
                    "a": 0.01, "d": 0.2, "s": 0.6, "r": 0.2, "amp": 0.45},
    "soft_lead": {"type": "synth", "wave": "triangle", "cutoff": 2200, "q": 0.7,
                  "a": 0.02, "d": 0.2, "s": 0.6, "r": 0.3, "amp": 0.5},
    "fm_bell": {"type": "fm", "ratio": 3.5, "index": 4.0, "index_decay": 3.0,
                "a": 0.002, "d": 0.5, "s": 0.2, "r": 0.5, "amp": 0.5},
    "fm_epiano": {"type": "fm", "ratio": 2.0, "index": 2.0, "index_decay": 2.5,
                  "a": 0.005, "d": 0.6, "s": 0.4, "r": 0.5, "amp": 0.5},
    "karplus_guitar": {"type": "pluck", "decay": 0.997, "amp": 0.6},

    # --- Presets RICHES & DOUX (anti-criard) ---------------------------------
    # Leads : épaisseur par unison + détune, cutoff modéré pour rester chaud.
    "supersaw_lead": {"type": "synth", "wave": "saw", "cutoff": 2000, "q": 0.7,
                      "voices": 7, "detune": 18, "a": 0.02, "d": 0.25, "s": 0.7,
                      "r": 0.35, "amp": 0.32},
    "warm_brass": {"type": "synth", "wave": "saw", "cutoff": 1600, "q": 0.7,
                   "voices": 4, "detune": 10, "a": 0.06, "d": 0.2, "s": 0.75,
                   "r": 0.3, "amp": 0.36},
    "mellow_lead": {"type": "synth", "wave": "triangle", "cutoff": 1700, "q": 0.7,
                    "voices": 3, "detune": 8, "a": 0.03, "d": 0.2, "s": 0.65,
                    "r": 0.35, "amp": 0.42},

    # Basses : sub-grave contenu, détune profond pour la reese, filtrage doux.
    "deep_house_bass": {"type": "synth", "wave": "saw", "cutoff": 500, "q": 1.0,
                        "voices": 2, "detune": 6, "a": 0.008, "d": 0.16,
                        "s": 0.65, "r": 0.14, "amp": 0.8},
    "reese_bass": {"type": "synth", "wave": "saw", "cutoff": 700, "q": 1.1,
                   "voices": 5, "detune": 22, "a": 0.01, "d": 0.2, "s": 0.8,
                   "r": 0.18, "amp": 0.5},
    "wobble_bass": {"type": "synth", "wave": "saw", "cutoff": 800, "q": 2.0,
                    "voices": 3, "detune": 12, "a": 0.01, "d": 0.25, "s": 0.7,
                    "r": 0.2, "amp": 0.5},

    # Pads : attaque longue, cutoff bas, nappe douce et large.
    "dreamy_pad": {"type": "synth", "wave": "saw", "cutoff": 1200, "q": 0.7,
                   "voices": 6, "detune": 16, "a": 0.8, "d": 0.9, "s": 0.7,
                   "r": 1.5, "amp": 0.22},
    "glass_pad": {"type": "synth", "wave": "triangle", "cutoff": 1500, "q": 0.7,
                  "voices": 4, "detune": 10, "a": 0.7, "d": 0.8, "s": 0.65,
                  "r": 1.4, "amp": 0.26},
    "choir_pad": {"type": "synth", "wave": "triangle", "cutoff": 1300, "q": 0.7,
                  "voices": 5, "detune": 12, "a": 0.9, "d": 1.0, "s": 0.7,
                  "r": 1.8, "amp": 0.24},

    # Keys / e-pianos doux via FM peu modulée.
    "soft_keys": {"type": "fm", "ratio": 1.0, "index": 1.2, "index_decay": 2.0,
                  "a": 0.005, "d": 0.5, "s": 0.45, "r": 0.5, "amp": 0.5},
    "warm_epiano": {"type": "fm", "ratio": 2.0, "index": 1.6, "index_decay": 3.0,
                    "a": 0.004, "d": 0.7, "s": 0.35, "r": 0.6, "amp": 0.5},

    # Cloches / boîtes à musique douces (FM, index modéré pour éviter le criard).
    "bell_soft": {"type": "fm", "ratio": 3.0, "index": 2.2, "index_decay": 3.5,
                  "a": 0.003, "d": 0.7, "s": 0.15, "r": 0.7, "amp": 0.45},
    "music_box": {"type": "fm", "ratio": 4.0, "index": 1.8, "index_decay": 4.0,
                  "a": 0.002, "d": 0.5, "s": 0.0, "r": 0.5, "amp": 0.42},

    # Plucks / mallets chauds.
    "pluck_warm": {"type": "synth", "wave": "triangle", "cutoff": 1600, "q": 0.7,
                   "voices": 2, "detune": 6, "a": 0.003, "d": 0.22, "s": 0.0,
                   "r": 0.18, "amp": 0.5},
    "mallet": {"type": "fm", "ratio": 5.0, "index": 1.4, "index_decay": 5.0,
               "a": 0.002, "d": 0.35, "s": 0.0, "r": 0.3, "amp": 0.45},
}


def _build_sample_preset(spec: dict) -> dict:
    """Résout les zones_src en zones réelles (fichiers existants)."""
    p = {k: v for k, v in spec.items() if k != "zones_src"}
    p["zones"] = _zones("", spec["zones_src"])
    return p


def list_presets() -> Dict[str, List[str]]:
    """Catalogue par catégorie."""
    samples_ok = [n for n, s in _SAMPLE_INSTRUMENTS.items()
                  if _zones("", s["zones_src"])]
    return {
        "samples_acoustic": samples_ok,
        "drumkit": ["drumkit_808"] if os.path.exists(
            os.path.join(_SAMPLES_DIR, "drums", "kick_808_01.wav")) else [],
        "synth": list(_SYNTH_PRESETS.keys()),
    }


def get_preset(name: str) -> Dict[str, Any]:
    """Retourne le dict instrument prêt à l'emploi pour un preset nommé.

    Lève KeyError si inconnu. Pour les samples, ne renvoie que si des fichiers
    existent (sinon KeyError -> l'agent prendra un synthé).
    """
    if name in _SAMPLE_INSTRUMENTS:
        spec = _SAMPLE_INSTRUMENTS[name]
        if not _zones("", spec["zones_src"]):
            raise KeyError(f"preset sample '{name}' : aucun fichier présent")
        return _build_sample_preset(spec)
    if name == "drumkit_808":
        return dict(_DRUMKIT_808)
    if name in _SYNTH_PRESETS:
        return dict(_SYNTH_PRESETS[name])
    raise KeyError(f"preset inconnu: {name}")


if __name__ == "__main__":
    import json
    cat = list_presets()
    print(json.dumps(cat, indent=2))
    # vérifie qu'on peut construire chaque preset
    for cats in cat.values():
        for n in cats:
            try:
                p = get_preset(n)
                z = len(p.get("zones", [])) if "zones" in p else "-"
                print(f"  {n:18s} {p['type']:16s} zones={z}")
            except KeyError as e:
                print(f"  {n:18s} ERREUR {e}")
