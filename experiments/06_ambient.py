"""
06_ambient.py — Ambient / cinématique SANS BATTERIE. Test EXTRÊME des principes.

Question : les 10 principes survivent-ils à l'absence totale de rythme ?
Ici P9 (swing) et la part "groove métrique" de P8 ne s'appliquent pas. Les
principes centraux deviennent :
  - P2 (contour / arc d'intensité sur TOUTE la durée — l'arc devient la forme)
  - P7 (respiration : le silence est l'élément structurant principal)
  - P3 (mouvement conjoint lent : nappes et top-line bougent par petits pas)
  - P5 (ancrage harmonique : la top-line tombe sur les notes d'accord)
  - P6 / P10 (motif + évolution lente sur la durée)

Structure : 3 versions A/B/C, même tempo / même longueur / mêmes instruments.
Seule la méthode de composition change.

  A — naïf   : accords plaqués random, top-line dense et aléatoire, volume plat,
               aucune reverb, aucune évolution. Statique, sans direction.
  B — principes : drone tenu, progression lente modale, nappes qui se fondent,
               top-line clairsemée ancrée, arc d'intensité (cutoff + gain qui
               montent vers un climax aux ~2/3 puis redescendent), reverb longue.
  C — poussé : arc plus dramatique (climax cinématique), espace encore plus
               grand (rest_prob plus haut), nappe supplémentaire qui entre au
               climax, delay/reverb plus profonds.

NB technique : engine/render.py n'exécute PAS les courbes Automation au rendu.
L'évolution (cutoff/gain qui s'ouvrent) est donc réalisée *concrètement* en
faisant varier cutoff/vel accord par accord et note par note (P2 appliqué à la
matière, pas seulement à la métadonnée). On stocke quand même l'arc dans une
Automation côté JSON pour la lisibilité / éditabilité.
"""

from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.join(ROOT, "knowledge"))

from song import Song, Track, Note, FX, Automation, Section  # noqa: E402
from render import render_to_wav, render_song  # noqa: E402
import theory  # noqa: E402
from melody import (PhraseConfig, generate_phrase, degree_to_midi,  # noqa: E402
                    snap_to_scale)

RENDERS = os.path.join(ROOT, "renders")
os.makedirs(RENDERS, exist_ok=True)

# ---------------------------------------------------------------------------
# Cadre commun à A/B/C (identique pour comparer à l'oreille)
# ---------------------------------------------------------------------------
TEMPO = 64                      # lent, temps suspendu
KEY = "D"
SCALE = "dorian"                # modal, couleur cinématique douce
ROOT_MIDI = 50                  # D3
SCALE_INTERVALS = theory.SCALES[SCALE]
BEATS_PER_BAR = 4
N_BARS = 20                     # ~75 s à 64 BPM -> durée longue, évolution lente
TOTAL_BEATS = N_BARS * BEATS_PER_BAR

# Progression modale lente : 2 accords qui se fondent (Imaj-ish dorian),
# chaque accord tenu 4 mesures -> 5 cycles sur 20 mesures.
# i (Dm), bVII (C), IV (G), i (Dm) — couleur dorienne, mouvement conjoint des fondamentales.
PROG_DEGREES = [0, 6, 3, 0]     # degrés de gamme (dorian) des fondamentales
BARS_PER_CHORD = 4              # 4 accords * 4 mesures = 16 ; on boucle pour 20


def chord_root_midi_at_bar(bar: int) -> int:
    deg = PROG_DEGREES[(bar // BARS_PER_CHORD) % len(PROG_DEGREES)]
    return degree_to_midi(deg, ROOT_MIDI, SCALE_INTERVALS)


def chord_voicing(root_midi: int, n: int = 4) -> list[int]:
    """Voicing étalé maj7/min7-ish diatonique, empilé en tierces de gamme."""
    # empile des degrés 0,2,4,6 de la gamme à partir de la fondamentale
    base_deg = _nearest_degree(root_midi)
    degs = [base_deg, base_deg + 2, base_deg + 4, base_deg + 6][:n]
    return [degree_to_midi(d, ROOT_MIDI, SCALE_INTERVALS) for d in degs]


def _nearest_degree(midi: int) -> int:
    rel = midi - ROOT_MIDI
    octave, semi = divmod(rel, 12)
    best_i = min(range(len(SCALE_INTERVALS)),
                 key=lambda i: abs(SCALE_INTERVALS[i] - semi))
    return octave * len(SCALE_INTERVALS) + best_i


# ---------------------------------------------------------------------------
# Instruments (mêmes timbres pour A/B/C ; seule la composition change)
# ---------------------------------------------------------------------------
def pad_instrument(cutoff: float) -> dict:
    return {"type": "synth", "wave": "saw", "a": 1.2, "d": 1.5, "s": 0.8,
            "r": 3.0, "cutoff": cutoff, "q": 0.5, "voices": 5, "detune": 22.0,
            "amp": 0.5}


def drone_instrument() -> dict:
    return {"type": "synth", "wave": "triangle", "a": 2.0, "d": 2.0, "s": 0.9,
            "r": 4.0, "cutoff": 600, "q": 0.4, "voices": 3, "detune": 10.0,
            "amp": 0.7}


def bell_instrument() -> dict:
    return {"type": "fm", "ratio": 3.5, "index": 4.0, "index_decay": 3.0,
            "a": 0.005, "d": 2.5, "s": 0.0, "r": 2.5, "amp": 0.55}


# ---------------------------------------------------------------------------
# Arc d'intensité (P2) — enveloppe macro sur TOUTE la durée, climax aux ~2/3
# ---------------------------------------------------------------------------
def intensity_arc(x: float, climax: float = 0.66, sharp: float = 1.0) -> float:
    """x in [0,1] -> [0,1]. Monte vers `climax` puis redescend. Cloche asymétrique."""
    if x <= climax:
        v = x / climax
    else:
        v = 1.0 - (x - climax) / (1.0 - climax)
    v = max(0.0, min(1.0, v))
    return v ** sharp if v < 1 else 1.0


# ===========================================================================
# VERSION A — NAÏF : random plaqué, dense, plat, pas de reverb, pas d'évolution
# ===========================================================================
def build_A() -> Song:
    rng = np.random.default_rng(42)
    s = Song(tempo=TEMPO, key=KEY, scale=SCALE, time_sig=[4, 4], name="06_ambient_A_naif")

    # Pad : un accord random plaqué par mesure, notes random de la gamme, volume plat,
    # cutoff fixe, pas de fondu entre accords (ils s'arrêtent net puis recommencent).
    pad = s.add_track(Track("pad", pad_instrument(cutoff=2200), gain=0.8))
    scale_pool = [degree_to_midi(d, ROOT_MIDI + 12, SCALE_INTERVALS) for d in range(8)]
    for bar in range(N_BARS):
        start = bar * BEATS_PER_BAR
        notes = rng.choice(scale_pool, size=4, replace=False)
        for p in notes:
            # durée = 1 mesure pile, vélocité constante (plat), aucun chevauchement
            pad.add(Note(int(p), start=start, dur=BEATS_PER_BAR * 0.98, vel=0.6))

    # "Drone" : ici pas vraiment un drone — note grave qui change au hasard chaque mesure.
    drone = s.add_track(Track("drone", drone_instrument(), gain=0.7))
    for bar in range(N_BARS):
        p = int(rng.choice([ROOT_MIDI - 12, ROOT_MIDI - 10, ROOT_MIDI - 7, ROOT_MIDI - 5]))
        drone.add(Note(p, start=bar * BEATS_PER_BAR, dur=BEATS_PER_BAR * 0.98, vel=0.7))

    # Top-line : DENSE et aléatoire, aucune respiration, aucun ancrage, aucun contour.
    bell = s.add_track(Track("bell", bell_instrument(), gain=0.6))
    n_notes = N_BARS * 4  # une note toutes les noires -> saturé pour de l'ambient
    for i in range(n_notes):
        start = i * 1.0
        p = int(rng.choice(scale_pool)) + 12
        bell.add(Note(p, start=start, dur=1.0, vel=float(rng.uniform(0.4, 0.9))))

    # Pas de reverb, pas de delay. Sonne sec, statique, sans espace ni direction.
    return s


# ===========================================================================
# VERSION B — PRINCIPES : drone tenu, progression lente, fondus, arc, respiration
# ===========================================================================
def build_B(push: bool = False) -> Song:
    """push=False -> B ; push=True -> C (arc plus dramatique, plus d'espace)."""
    rng = np.random.default_rng(7 if not push else 11)
    name = "06_ambient_C_pousse" if push else "06_ambient_B_principes"
    s = Song(tempo=TEMPO, key=KEY, scale=SCALE, time_sig=[4, 4], name=name)

    climax = 0.68 if push else 0.66
    sharp = 1.6 if push else 1.0          # C : montée plus tendue (plus dramatique)
    rest_prob = 0.62 if push else 0.5     # C : encore plus d'espace
    pad_cut_lo, pad_cut_hi = (420, 4200) if push else (650, 3000)  # C : ouverture + large

    # --- DRONE (P de basse / pedal tone) : UNE note grave tenue en continu ---
    # Pedal tonique D, tenue sur tout le morceau (re-déclenchée par grands blocs
    # pour que l'attaque longue respire, mais hauteur constante = vrai drone).
    drone = s.add_track(Track("drone", drone_instrument(), gain=0.75))
    block = 8.0  # beats : re-trigger doux toutes les 2 mesures (recouvrement par release long)
    t = 0.0
    while t < TOTAL_BEATS:
        x = t / TOTAL_BEATS
        vel = 0.55 + 0.25 * intensity_arc(x, climax, sharp)   # le drone enfle avec l'arc
        drone.add(Note(ROOT_MIDI - 12, start=t, dur=block + 1.0, vel=float(vel)))
        t += block

    # --- NAPPES (pads) : accords tenus plusieurs mesures, qui se fondent ---
    # Évolution P2 : le cutoff s'ouvre lentement vers le climax (filtre qui s'ouvre),
    # réalisé en posant une nappe par accord avec un instrument au cutoff interpolé.
    # Mouvement conjoint P3 : voicings proches (notes communes entre accords).
    n_chords = N_BARS // BARS_PER_CHORD  # 5 blocs d'accords
    prev_voicing = None
    for c in range(n_chords):
        bar = c * BARS_PER_CHORD
        start = bar * BEATS_PER_BAR
        dur = BARS_PER_CHORD * BEATS_PER_BAR
        x = (start + dur * 0.5) / TOTAL_BEATS
        env = intensity_arc(x, climax, sharp)
        cutoff = pad_cut_lo + (pad_cut_hi - pad_cut_lo) * env
        gain_arc = 0.55 + 0.35 * env

        root = chord_root_midi_at_bar(bar)
        voicing = chord_voicing(root + 12, n=4)
        # voice-leading léger : on garde l'ordre, le mouvement reste petit par construction
        prev_voicing = voicing

        pad = s.add_track(Track(f"pad{c}", pad_instrument(cutoff=cutoff), gain=gain_arc))
        # léger strum/roll (P8 sur l'harmonie) : les voix n'entrent pas pile ensemble
        for vi, p in enumerate(voicing):
            roll = vi * 0.08
            pad.add(Note(int(p), start=start + roll, dur=dur - roll + 2.0,
                         vel=float(0.5 + 0.15 * env)))
        # nappe d'octave supérieure qui ENTRE au climax (C : arrangement P10/P2)
        if push and 0.45 < x < 0.9:
            hi = s.add_track(Track(f"padhi{c}", pad_instrument(cutoff=cutoff * 1.3),
                                   gain=0.3 * env))
            for p in voicing[:3]:
                hi.add(Note(int(p) + 12, start=start, dur=dur + 2.0, vel=0.4))
        # reverb/delay posés en fin (chaîne par piste)
        pad.add_fx(FX("reverb", {"decay": 5.0 if push else 4.0,
                                 "mix": 0.55 if push else 0.45,
                                 "pre_delay": 0.04, "damp": 4500}))

    # --- TEXTURE / MÉLODIE FLOTTANTE (cloches FM) : éparse, ancrée, contour lent ---
    # P7 respiration : rest_prob élevé. P3 conjoint. P5 ancrage sur l'accord courant.
    # P2 : la densité ET la hauteur suivent l'arc (plus dense + plus haut vers le climax).
    bell = s.add_track(Track("bell", bell_instrument(), gain=0.5))

    # grille candidate : une position possible toutes les 2 noires (lent), sur tout le morceau
    positions = [i * 2.0 for i in range(int(TOTAL_BEATS // 2))]

    def chord_degrees_at(beat):
        bar = int(beat // BEATS_PER_BAR)
        root = chord_root_midi_at_bar(bar)
        # degrés (dans la gamme) des notes de l'accord, pour ancrer la top-line
        return [_nearest_degree(p) for p in chord_voicing(root, n=4)]

    cfg = PhraseConfig(
        root_midi=ROOT_MIDI + 12,
        scale_intervals=SCALE_INTERVALS,
        contour="arch",                 # arche = monte aux 2/3 puis résout (P2)
        range_degrees=10,
        low_degree=0,
        step_ratio=0.85,                # mouvement très conjoint (P3)
        rest_prob=rest_prob,            # beaucoup de silence (P7)
        leap_recover=True,
    )
    phrase = generate_phrase(positions, cfg, rng, chord_degrees_at=chord_degrees_at)
    for beat, midi in phrase:
        if midi is None:
            continue
        x = beat / TOTAL_BEATS
        env = intensity_arc(x, climax, sharp)
        # P7+P2 : on raréfie ENCORE plus les notes hors-climax (espace au début/fin)
        keep_p = 0.35 + 0.55 * env
        if rng.random() > keep_p:
            continue
        vel = 0.30 + 0.40 * env
        bell.add(Note(int(midi), start=beat, dur=3.0, vel=float(vel)))

    bell.add_fx(
        FX("delay", {"time_beats": 3.0, "feedback": 0.45 if push else 0.38,
                     "mix": 0.4 if push else 0.32}),
        FX("reverb", {"decay": 6.0 if push else 4.5, "mix": 0.55 if push else 0.45,
                      "pre_delay": 0.05, "damp": 4000}),
    )

    # --- Automation (métadonnée d'éditabilité : l'arc d'intensité, lisible) ---
    # Non exécutée au rendu (cf. note d'en-tête) mais documente l'intention P2.
    arc_pts = [[round(b, 2), round(intensity_arc(b / TOTAL_BEATS, climax, sharp), 3)]
               for b in range(0, int(TOTAL_BEATS) + 1, 4)]
    s.master_fx = []  # master propre ; l'espace est par piste
    # on attache l'automation d'arc sur la piste bell (porteuse du contour)
    bell.automation.append(Automation("intensity_arc", arc_pts))

    # --- Sections (forme cinématique : intro / montée / climax / résolution) ---
    s.sections = [
        Section("intro",      0,                       TOTAL_BEATS * 0.25),
        Section("montee",     TOTAL_BEATS * 0.25,      TOTAL_BEATS * 0.43),
        Section("climax",     TOTAL_BEATS * 0.68 - 8,  16),
        Section("resolution", TOTAL_BEATS * 0.78,      TOTAL_BEATS * 0.22),
    ]

    # léger compresseur master pour coller l'espace, doux
    s.master_fx = [FX("compressor", {"threshold_db": -20, "ratio": 2.0,
                                     "attack": 0.05, "release": 0.4, "makeup_db": 2})]
    return s


# ===========================================================================
# Rendu + checks de santé
# ===========================================================================
def health(song: Song, label: str) -> dict:
    audio = render_song(song)
    peak = float(np.max(np.abs(audio)))
    rms = float(np.sqrt(np.mean(audio ** 2)))
    n_clip = int(np.sum(np.abs(audio) >= 0.999))
    dur = audio.shape[0] / 48000.0
    print(f"[{label}] peak={peak:.3f} rms={rms:.4f} clip={n_clip} dur={dur:.1f}s "
          f"tracks={len(song.tracks)}")
    return {"peak": peak, "rms": rms, "clip": n_clip, "dur": dur}


def main():
    songA = build_A()
    songB = build_B(push=False)
    songC = build_B(push=True)

    pA = os.path.join(RENDERS, "06_ambient_A_naif.wav")
    pB = os.path.join(RENDERS, "06_ambient_B_principes.wav")
    pC = os.path.join(RENDERS, "06_ambient_C_pousse.wav")
    pJ = os.path.join(RENDERS, "06_ambient_B.song.json")

    render_to_wav(songA, pA)
    render_to_wav(songB, pB)
    render_to_wav(songC, pC)
    songB.save(pJ)

    print("--- health ---")
    health(songA, "A")
    health(songB, "B")
    health(songC, "C")
    print("WAV:", pA)
    print("WAV:", pB)
    print("WAV:", pC)
    print("JSON:", pJ)

    # vérif rechargement JSON (preuve d'éditabilité)
    reloaded = Song.load(pJ)
    print("reload OK:", reloaded.name, "tracks=", len(reloaded.tracks),
          "sections=", len(reloaded.sections))


if __name__ == "__main__":
    main()
