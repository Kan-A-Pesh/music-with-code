"""
drill.py — Pattern rythmique réutilisable pour drill / trap (UK/NY).

Pourquoi ce module
------------------
La drill stresse les principes de groove DIFFÉREMMENT du boom-bap / lo-fi :

1. SWING SUR LES DOUBLES-CROCHES (P9), pas sur les croches. Et plus SUBTIL
   (~0.52-0.55) : la drill est plus "droite/nerveuse" que le lo-fi shuffle. Le
   swing s'applique donc au niveau 16 (swing_sixteenths), pas 8.

2. HI-HATS = motif de doubles-croches avec ROLLS occasionnels (P8 poussé). Un
   "roll" = un burst de plusieurs hats très rapprochés (triolets/sextolets) qui
   subdivise une position en 3 ou 4 micro-frappes accélérées. C'est la signature
   sonore de la trap moderne. Sans rolls + vélocité constante => sonne mort.

3. VÉLOCITÉS EN MOTIF (P8) : accents qui soulignent le ressenti demi-temps, plus
   des creux et des ghost-hats. Pas du bruit gaussien.

4. KICK SYNCOPÉ (pas four-on-the-floor) : déclenche le 808 (kick et 808 alignés).

5. SNARE / CLAP sur le TEMPS 3 (backbeat en demi-temps), pas 2 et 4.

6. RESPIRATION (P7) : beaucoup d'espace, peu d'éléments mais bien placés.

Conventions : temps en BEATS (noires). MIDI percu : 36=kick, 38=snare, 39=clap,
42=closed hat, 46=open hat. ms->beats : beats = ms/1000 * tempo/60.
Retourne des objets Note du moteur (engine/song.py).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import List, Sequence

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
from song import Note  # noqa: E402

KICK = 36
SNARE = 38
CLAP = 39
HAT = 42
OPEN_HAT = 46


def ms_to_beats(ms: float, tempo: float) -> float:
    """ms -> beats (noires) au tempo donné. beats = ms/1000 * tempo/60."""
    return ms / 1000.0 * tempo / 60.0


def swing16_pos(step: int, ratio: float) -> float:
    """Position en beats de la double-croche `step` avec swing au niveau 16.

    Une paire de doubles occupe 0.5 beat ; la 2e double de chaque paire est
    repoussée à `ratio` de l'intervalle (0.5=droit, ~0.54 swing subtil drill).
    """
    pair = step // 2
    base = pair * 0.5
    return base if step % 2 == 0 else base + 0.5 * ratio


@dataclass
class DrillConfig:
    """Réglages du groove drill.

    swing16          : swing des DOUBLES-croches (P9 au niveau 16). 0.5=droit,
                       ~0.53-0.55=subtil typique drill.
    hat_velocity     : MOTIF de vélocité des 16 doubles-croches d'une mesure (P8).
                       Accents soulignant le demi-temps, creux et ghost-hats.
    roll_steps       : positions (index de double-croche 0..15) où un roll PEUT
                       se déclencher.
    roll_prob        : proba qu'un roll se déclenche à une position éligible.
    roll_subdiv      : nb de micro-frappes d'un roll (3=triolet, 4=sextolet rapide).
    kick_steps       : positions (en doubles-croches) des kicks syncopés -> 808.
    snare_step       : double-croche du backbeat (8 = temps 3 en demi-temps).
    open_hat_prob    : proba d'ouvrir un hat en fin de mesure.
    timing_jitter_ms : grain de timing humain (faible, borné, triangulaire).
    vel_jitter       : grain de vélocité humain (faible).
    """
    swing16: float = 0.54
    hat_velocity: Sequence[float] = field(default_factory=lambda: [
        0.85, 0.34, 0.50, 0.30, 0.62, 0.32, 0.46, 0.36,
        0.78, 0.33, 0.48, 0.30, 0.58, 0.34, 0.52, 0.40,
    ])
    roll_steps: Sequence[int] = field(default_factory=lambda: [7, 14])
    roll_prob: float = 0.45
    roll_subdiv: int = 3
    kick_steps: Sequence[int] = field(default_factory=lambda: [0, 6, 11])
    snare_step: int = 8
    open_hat_prob: float = 0.25
    timing_jitter_ms: float = 6.0
    vel_jitter: float = 0.03
    kick_vel: float = 0.98
    snare_vel: float = 0.92


def _humanize(start, vel, cfg, tempo, rng):
    jb = ms_to_beats(cfg.timing_jitter_ms, tempo)
    dt = rng.triangular(-jb, 0.0, jb)
    dv = rng.uniform(-cfg.vel_jitter, cfg.vel_jitter)
    return max(0.0, start + dt), min(1.0, max(0.05, vel + dv))


def hats_bar(bar_index, rng, cfg, tempo, bpbar=4.0) -> List[Note]:
    """Une mesure de hi-hats : 16 doubles-croches swinguées + rolls + motif vél."""
    b0 = bar_index * bpbar
    notes: List[Note] = []
    motif = cfg.hat_velocity
    for step in range(16):
        pos = b0 + swing16_pos(step, cfg.swing16)
        base_vel = motif[step % len(motif)]
        # ROLL : burst de micro-frappes accélérées sur la durée d'une double-croche
        if step in cfg.roll_steps and rng.random() < cfg.roll_prob:
            # la double-croche dure 0.25 beat (sans swing) ; on la subdivise
            slot = 0.25
            n = cfg.roll_subdiv
            for k in range(n):
                rp = pos + (k / n) * slot
                # crescendo léger dans le roll
                rv = base_vel * (0.55 + 0.45 * (k + 1) / n)
                s, v = _humanize(rp, rv, cfg, tempo, rng)
                notes.append(Note(HAT, s, 0.07, v))
            continue
        pitch, dur = HAT, 0.10
        if step == 15 and rng.random() < cfg.open_hat_prob:
            pitch, dur = OPEN_HAT, 0.35
            base_vel = min(1.0, base_vel + 0.15)
        s, v = _humanize(pos, base_vel, cfg, tempo, rng)
        notes.append(Note(pitch, s, dur, v))
    return notes


def kick_snare_bar(bar_index, rng, cfg, tempo, bpbar=4.0,
                   variation=False) -> List[Note]:
    """Une mesure : kicks syncopés (déclenchent le 808) + snare/clap sur temps 3."""
    b0 = bar_index * bpbar
    notes: List[Note] = []
    ksteps = list(cfg.kick_steps)
    if variation:
        # variation de section (P10) : kick fantôme supplémentaire
        extra = rng.choice([3, 9, 13])
        if extra not in ksteps:
            ksteps.append(int(extra))
    for ks in ksteps:
        pos = b0 + swing16_pos(ks, cfg.swing16)
        s, v = _humanize(pos, cfg.kick_vel, cfg, tempo, rng)
        notes.append(Note(KICK, s, 0.5, v))
    # SNARE + CLAP empilés sur le temps 3 (demi-temps backbeat)
    spos = b0 + swing16_pos(cfg.snare_step, cfg.swing16)
    s, v = _humanize(spos, cfg.snare_vel, cfg, tempo, rng)
    notes.append(Note(SNARE, s, 0.3, v))
    s2, v2 = _humanize(spos, cfg.snare_vel * 0.8, cfg, tempo, rng)
    notes.append(Note(CLAP, s2, 0.3, v2))
    return notes


def kick_beats(bar_index, cfg, bpbar=4.0) -> List[float]:
    """Beats absolus des kicks d'une mesure — sert à aligner le 808 sur les kicks."""
    b0 = bar_index * bpbar
    return [b0 + swing16_pos(ks, cfg.swing16) for ks in cfg.kick_steps]
