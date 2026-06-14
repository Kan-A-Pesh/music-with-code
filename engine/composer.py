"""
composer.py — Générateur de morceaux LLM-piloté.

Le LLM décide (1 appel) un PLAN de haut niveau adapté au genre+mood ; nos modules
validés (voicing, melody, rhythm, instruments) réalisent ce plan en audio
multipiste éditable. Le LLM ne place jamais une note : il choisit la structure,
les progressions, l'énergie et où poser les tensions. C'est le garde-fou contre
le "chaos sans âme" de la composition LLM libre.

Pipeline :
    brief (genre, mood, key?, tempo?)
      -> [LLM] plan JSON (tempo, key, scale, sections[], progression/section,
                          énergie/section, instrumentation, tensions)
      -> [règles] réalisation : pour chaque section, construire drums/bass/
                  chords(voice-led)/melody(expressive) selon l'énergie, appliquer
                  humanisation + arc d'énergie + structure
      -> Song -> WAV + JSON éditable

Usage :
    python engine/composer.py "lo-fi nostalgique" --out renders/song
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List

import numpy as np

HERE = os.path.dirname(__file__)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
sys.path.insert(0, os.path.join(HERE, "..", "knowledge"))

import theory
from song import Song, Track, Note, FX, Section
from render import render_to_wav
import voicing as vo
import melody as mel
import rhythm as rh
import llm


# ===========================================================================
# 1. Le PLAN demandé au LLM
# ===========================================================================

PLAN_SYSTEM = """Tu es un directeur musical expert. On te donne un brief (genre, \
mood). Tu produis un PLAN de composition de haut niveau, PAS des notes.

Un autre système (avec des règles musicales validées : voice leading, notes \
étrangères expressives, humanisation du groove, synthèse) réalisera ton plan. \
Tu choisis donc la STRUCTURE et les INTENTIONS, lui s'occupe des détails.

Principes à respecter :
- Adapte la structure AU GENRE (lo-fi: intro/A/B/A'/outro ; house: intro/build/\
drop/breakdown/drop/outro ; pop: intro/couplet/refrain/... ; ambient: longues \
sections évolutives ; drill/trap: intro/main/variation).
- Donne un ARC D'ÉNERGIE cohérent (0.0 calme -> 1.0 intense), avec un sommet \
unique bien placé.
- Progressions: utilise le chiffrage romain (I ii iii IV V vi vii, majuscules/\
minuscules selon le degré). Reste dans une tonalité. Tu peux varier la \
progression entre sections.
- Place des TENSIONS expressives là où c'est musical (climax surtout): \
appoggiature (le "soupir"), emprunts modaux doux (iv, bVI, bVII), suspensions.
- Choisis un tempo et une tonalité adaptés au genre/mood."""


PLAN_SHAPE = """{
  "title": "string",
  "genre": "string",
  "tempo": <int BPM>,
  "key": "<C|Db|D|...|A|Bb|B>",
  "scale": "<major|natural_minor|dorian|phrygian|...>",
  "sections": [
    {
      "name": "intro|verse|chorus|build|drop|bridge|A|B|outro|...",
      "bars": <int 4|8|16>,
      "energy": <float 0..1>,
      "progression": ["I","V","vi","IV"],
      "elements": ["drums","bass","chords","melody"],
      "feel": "straight|swing|laidback|push",
      "tension": "none|appoggiatura|modal_borrow|suspension"
    }
  ],
  "instrumentation": {
    "drums": "boombap|fourfloor|trap|none",
    "bass": "fm|808|synth",
    "chords": "epiano|pad|stab",
    "melody": "triangle|saw|fm|pluck"
  },
  "rationale": "1-2 phrases sur tes choix"
}"""


def get_plan(brief: str, key: str = None, tempo: int = None,
             model: str = "sonnet") -> Dict[str, Any]:
    """Demande au LLM un plan de composition pour le brief donné."""
    constraints = ""
    if key:
        constraints += f"\nContrainte: tonalité = {key}."
    if tempo:
        constraints += f"\nContrainte: tempo = {tempo} BPM."
    prompt = (f"Brief: {brief}.{constraints}\n\n"
              f"Produis le plan de composition. Réponds UNIQUEMENT en JSON, "
              f"de cette forme exacte:\n{PLAN_SHAPE}")
    plan = llm.call_json(prompt, system=PLAN_SYSTEM, model=model)
    return plan


# ===========================================================================
# 2. RÉALISATION du plan par nos règles
# ===========================================================================

KEY_TO_MIDI = {"C": 60, "Db": 61, "C#": 61, "D": 62, "Eb": 63, "D#": 63,
               "E": 64, "F": 65, "Gb": 66, "F#": 66, "G": 67, "Ab": 68,
               "G#": 68, "A": 69, "Bb": 70, "A#": 70, "B": 71}

INSTR_PRESETS = {
    "epiano": {"type": "fm", "ratio": 2.0, "index": 2.2, "index_decay": 2.5,
               "a": 0.01, "d": 0.6, "s": 0.5, "r": 0.5, "amp": 0.4},
    "pad": {"type": "synth", "wave": "saw", "cutoff": 1600, "q": 0.7, "voices": 3,
            "detune": 8, "a": 0.4, "d": 0.6, "s": 0.6, "r": 0.8, "amp": 0.28},
    "stab": {"type": "synth", "wave": "saw", "cutoff": 1900, "q": 1.0, "voices": 2,
             "detune": 6, "a": 0.005, "d": 0.18, "s": 0.0, "r": 0.12, "amp": 0.4},
    "fm": {"type": "fm", "ratio": 1.0, "index": 1.2, "index_decay": 1.0,
           "a": 0.005, "d": 0.25, "s": 0.6, "r": 0.15, "amp": 0.9},
    "808": {"type": "808", "glide": 5, "glide_time": 0.07, "decay": 1.6,
            "drive": 1.8, "amp": 0.9},
    "synth": {"type": "synth", "wave": "saw", "cutoff": 1400, "q": 0.7,
              "a": 0.005, "d": 0.2, "s": 0.6, "r": 0.15, "amp": 0.7},
    "triangle": {"type": "synth", "wave": "triangle", "cutoff": 2600, "q": 0.7,
                 "a": 0.01, "d": 0.2, "s": 0.5, "r": 0.25, "amp": 0.5},
    "saw": {"type": "synth", "wave": "saw", "cutoff": 2400, "q": 0.8,
            "a": 0.01, "d": 0.2, "s": 0.5, "r": 0.25, "amp": 0.45},
    "pluck": {"type": "pluck", "decay": 0.996, "amp": 0.7},
}


_ROMAN_DEGREE = {"i": 0, "ii": 1, "iii": 2, "iv": 3, "v": 4, "vi": 5, "vii": 6}
# offsets en demi-tons des degrés dans la gamme majeure (pour les altérations)
_MAJOR_STEPS = [0, 2, 4, 5, 7, 9, 11]


def _roman_to_chord(roman: str, root_midi: int, scale: str) -> List[int]:
    """Convertit un chiffrage romain (avec altérations b/#) en notes MIDI 7e.

    Gère : majuscule/minuscule (qualité), préfixe b/# (degré abaissé/haussé),
    suffixes ° (dim), 7/maj7/etc. Robuste aux notations du LLM (bVII, bVI, V7…).
    """
    s = roman.strip()
    # altération de degré
    accidental = 0
    while s and s[0] in "b#♭♯":
        accidental += -1 if s[0] in "b♭" else 1
        s = s[1:]
    # qualité explicite en suffixe
    suffix = ""
    core = ""
    for ch in s:
        if ch.lower() in "iv" and not suffix:
            core += ch
        else:
            suffix += ch
    core_l = core.lower()
    if core_l not in _ROMAN_DEGREE:
        return theory.chord(root_midi, "maj7")
    deg = _ROMAN_DEGREE[core_l]
    is_minor_scale = scale not in ("major", "ionian", "lydian", "mixolydian")
    # racine de l'accord
    semis = _MAJOR_STEPS[deg]
    if is_minor_scale and not accidental:
        # en mineur, certains degrés sont naturellement abaissés (III VI VII)
        minor_steps = theory.SCALES["natural_minor"]
        semis = minor_steps[deg]
    chord_root = root_midi + semis + accidental
    # qualité : explicite si suffixe, sinon casse du chiffrage
    suf = suffix.lower().replace("maj", "M")
    if "°" in suffix or "dim" in suf:
        qual = "dim7"
    elif "ø" in suffix or "m7b5" in suf or "halfdim" in suf:
        qual = "m7b5"
    elif "M7" in suffix or "maj7" in suf:
        qual = "maj7"
    elif core.isupper():
        qual = "dom7" if ("7" in suffix and "M" not in suffix) else "maj7"
    else:
        qual = "min7"
    try:
        return theory.chord(chord_root, qual)
    except Exception:
        return theory.chord(chord_root, "maj7")


def _section_chords(section: Dict, root_midi: int, scale: str) -> List[List[int]]:
    """Une grille d'accords (1 par mesure) pour la section, voice-leadée."""
    romans = section.get("progression") or ["I", "V", "vi", "IV"]
    bars = section.get("bars", 8)
    raw = [_roman_to_chord(romans[b % len(romans)], root_midi, scale)
           for b in range(bars)]
    v0 = vo.initial_voicing(raw[0], center=64)
    return vo.lead_voicings(raw, v0)


def realize(plan: Dict[str, Any], seed: int = 7) -> Song:
    """Transforme le plan LLM en Song complet via nos règles."""
    rng = np.random.default_rng(seed)
    tempo = int(plan.get("tempo", 90))
    key = plan.get("key", "C")
    scale = plan.get("scale", "major")
    root = KEY_TO_MIDI.get(key, 60)
    bpbar = 4.0
    instr = plan.get("instrumentation", {})

    song = Song(tempo=tempo, key=key, scale=scale, name=plan.get("title", "llm_song"))

    # presets instruments selon le plan
    chord_preset = INSTR_PRESETS.get(instr.get("chords", "epiano"), INSTR_PRESETS["epiano"])
    bass_preset = INSTR_PRESETS.get(instr.get("bass", "fm"), INSTR_PRESETS["fm"])
    mel_preset = INSTR_PRESETS.get(instr.get("melody", "triangle"), INSTR_PRESETS["triangle"])

    drums = Track("drums", {"type": "drums"}); drums.gain = 0.9
    bass = Track("bass", dict(bass_preset)); bass.gain = 0.85
    bass.fx = [FX("eq", {"lowpass": 2600})]
    chords = Track("chords", dict(chord_preset)); chords.gain = 0.7
    chords.fx = [FX("eq", {"highpass": 170}),
                 FX("reverb", {"decay": 1.5, "mix": 0.22, "damp": 4500})]
    melody = Track("melody", dict(mel_preset)); melody.gain = 0.6
    melody.fx = [FX("delay", {"time_beats": 0.75, "feedback": 0.28, "mix": 0.18}),
                 FX("reverb", {"decay": 1.6, "mix": 0.2, "damp": 5000})]

    SCALE = theory.SCALES.get(scale, theory.SCALES["major"])
    bar_cursor = 0
    drum_style = instr.get("drums", "boombap")

    # repère le sommet d'énergie global (pour l'appoggiature au climax du morceau)
    energies = [s.get("energy", 0.5) for s in plan.get("sections", [])]
    peak_section = int(np.argmax(energies)) if energies else 0

    for si, section in enumerate(plan.get("sections", [])):
        bars = int(section.get("bars", 8))
        b_start = bar_cursor * bpbar
        elements = section.get("elements", ["drums", "bass", "chords", "melody"])
        energy = float(section.get("energy", 0.5))
        feel = section.get("feel", "swing")
        voicings = _section_chords(section, root, scale)

        song.sections.append(Section(section.get("name", f"S{si}"),
                                     b_start, bars * bpbar))

        # --- DRUMS (selon le style et l'énergie) ---
        if "drums" in elements and drum_style != "none":
            _add_drums(drums, b_start, bars, bpbar, drum_style, energy, feel, rng)

        # --- BASS (fondamentale + rebond, ancrée) ---
        if "bass" in elements:
            for b in range(bars):
                b0 = b_start + b * bpbar
                rootn = voicings[b][0] - 12
                bass.events.append(Note(rootn, b0, 1.8, 0.85))
                if energy > 0.4:
                    bass.events.append(Note(rootn + 7, b0 + 2.5, 0.6, 0.7))

        # --- CHORDS (voice-led, déjà) ---
        if "chords" in elements:
            for b in range(bars):
                b0 = b_start + b * bpbar
                hits = [(0.0, 2.4)] if energy < 0.4 else [(0.0, 2.2), (2.5, 1.2)]
                for hit, dur in hits:
                    for k, n in enumerate(voicings[b]):
                        chords.events.append(Note(int(n), b0 + hit + k * 0.012,
                                                  dur, 0.5 + 0.1 * energy))

        # --- MELODY (dirigée + expressive, sur les sections assez énergiques) ---
        if "melody" in elements and energy >= 0.35:
            _add_melody(melody, b_start, bars, bpbar, voicings, SCALE, root,
                        section, (si == peak_section), rng, mel_preset)

        bar_cursor += bars

    # humanisation corrélée globale (timing + vélocités en motif)
    if drums.events:
        drums.events = rh.humanize(drums.events, timing_ms=7, tempo=tempo, rng=rng)
    if chords.events:
        chords.events = rh.humanize(chords.events, timing_ms=5, tempo=tempo, rng=rng)
    if bass.events:
        bass.events = rh.humanize(bass.events, timing_ms=6, tempo=tempo, rng=rng)

    song.tracks = [t for t in [drums, bass, chords, melody] if t.events]

    # master selon genre
    genre = (plan.get("genre", "") + " " + plan.get("title", "")).lower()
    song.master_fx = _master_for(genre)
    return song


def _add_drums(track, b_start, bars, bpbar, style, energy, feel, rng):
    swing = 0.06 if feel in ("swing", "laidback") else 0.0
    for b in range(bars):
        b0 = b_start + b * bpbar
        if style == "fourfloor":
            for p in range(4):
                track.events.append(Note(36, b0 + p, 0.4, 0.95))
            for p in (1, 3):
                track.events.append(Note(38, b0 + p, 0.3, 0.8))
            for e in range(8):
                if e % 2 == 1:
                    track.events.append(Note(46, b0 + e * 0.5, 0.2, 0.4))
        elif style == "trap":
            for p in (0.0, 2.5):
                track.events.append(Note(36, b0 + p, 0.4, 0.95))
            track.events.append(Note(38, b0 + 2.0, 0.3, 0.8))
            n_hat = 16 if energy > 0.6 else 8
            for e in range(n_hat):
                track.events.append(Note(42, b0 + e * (4.0 / n_hat), 0.08,
                                         0.45 if e % 2 == 0 else 0.3))
        else:  # boombap
            for kp in (0.0, 2.5):
                track.events.append(Note(36, b0 + kp, 0.4, 0.95))
            for sp in (1.0, 3.0):
                track.events.append(Note(38, b0 + sp, 0.3, 0.85))
            n_hat = 8 if energy > 0.3 else 4
            for e in range(n_hat):
                pos = e * (4.0 / n_hat) + (swing * 0.5 if e % 2 else 0)
                track.events.append(Note(42, b0 + pos, 0.12,
                                         0.5 if e % 2 == 0 else 0.32))


def _add_melody(track, b_start, bars, bpbar, voicings, SCALE, root, section,
                is_peak, rng, preset):
    # registre mélodie : 1 octave au-dessus de la tonique
    mroot = root + 12
    grid = [0.0, 0.5, 1.0, 2.0, 2.5, 3.0]
    contour = "arch"
    energy = float(section.get("energy", 0.5))
    rng_d = section.get("tension", "none")

    def chord_at(beat):
        bar = int((beat - b_start) // bpbar) % len(voicings)
        return voicings[max(0, min(bar, len(voicings) - 1))]

    all_pairs = []
    for b in range(0, bars, 2):  # phrase de 2 mesures
        base = b_start + b * bpbar
        cfg = mel.PhraseConfig(root_midi=mroot, scale_intervals=SCALE,
                               contour=contour, range_degrees=6 + int(energy * 3),
                               low_degree=0, step_ratio=0.8,
                               rest_prob=0.25 - energy * 0.1)
        abs_fn = (lambda bb, base=base: chord_at(base + bb))
        notes = mel.generate_phrase(grid, cfg, rng, chord_degrees_at=abs_fn)
        # appoggiature au climax du morceau (section de pic), au milieu de la phrase
        climax = (bpbar) if (is_peak and b == (bars // 2 // 2) * 2) else None
        decorated = mel.add_expressive_tones(
            notes, abs_fn, SCALE, mroot, rng,
            climax_beat=climax, appoggiatura_at_climax=(climax is not None),
            passing_prob=0.4, neighbor_prob=0.25,
            suspension_prob=0.15 if rng_d == "suspension" else 0.08,
            blue_prob=0.0)
        for (bb, m) in decorated:
            all_pairs.append((base + bb, m))

    all_pairs.sort()
    for k, (bt, m) in enumerate(all_pairs):
        nxt = all_pairs[k + 1][0] if k + 1 < len(all_pairs) else bt + 0.5
        dur = min(0.9, max(0.22, (nxt - bt) * 0.9))
        strong = abs(bt - round(bt)) < 1e-6
        track.events.append(Note(int(m), bt, dur, 0.7 if strong else 0.55))


def _master_for(genre: str) -> List[FX]:
    if "lo-fi" in genre or "lofi" in genre or "chill" in genre:
        return [FX("saturate", {"drive": 1.4, "mix": 0.4}),
                FX("bitcrush", {"bits": 12}),
                FX("compressor", {"threshold_db": -16, "ratio": 2.5,
                                  "attack": 0.01, "release": 0.12, "makeup_db": 3}),
                FX("eq", {"highpass": 35, "lowpass": 14000})]
    if "house" in genre or "edm" in genre or "techno" in genre:
        return [FX("compressor", {"threshold_db": -14, "ratio": 3.0,
                                  "attack": 0.005, "release": 0.1, "makeup_db": 3}),
                FX("eq", {"highpass": 30})]
    return [FX("compressor", {"threshold_db": -15, "ratio": 2.5, "makeup_db": 2}),
            FX("eq", {"highpass": 32, "lowpass": 16000})]


# ===========================================================================
# 3. Entrée principale
# ===========================================================================

def compose(brief: str, out_base: str, key: str = None, tempo: int = None,
            seed: int = 7, model: str = "sonnet") -> Dict[str, Any]:
    """Génère un morceau complet depuis un brief. Écrit WAV + plan + song JSON."""
    print(f"[1/3] LLM compose le plan pour: « {brief} » ...")
    plan = get_plan(brief, key=key, tempo=tempo, model=model)
    os.makedirs(os.path.dirname(os.path.abspath(out_base)), exist_ok=True)
    with open(out_base + ".plan.json", "w") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
    print(f"      plan: {plan.get('title')} — {plan.get('genre')} — "
          f"{plan.get('tempo')}bpm {plan.get('key')} {plan.get('scale')} — "
          f"{len(plan.get('sections', []))} sections")

    print("[2/3] Réalisation par les règles validées ...")
    song = realize(plan, seed=seed)
    song.save(out_base + ".song.json")

    print("[3/3] Rendu audio ...")
    render_to_wav(song, out_base + ".wav")
    print(f"      WAV : {out_base}.wav  ({song.total_beats():.0f} beats, "
          f"{song.beats_to_sec(song.total_beats()):.1f}s, "
          f"{len(song.tracks)} pistes)")
    return plan


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("brief", help="ex: 'lo-fi nostalgique pluvieux'")
    ap.add_argument("--out", default="renders/llm_song")
    ap.add_argument("--key", default=None)
    ap.add_argument("--tempo", type=int, default=None)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    compose(a.brief, a.out, key=a.key, tempo=a.tempo, seed=a.seed, model=a.model)
