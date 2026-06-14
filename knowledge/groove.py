"""
groove.py — Module réutilisable de groove pour batterie boom-bap / lo-fi.

Pourquoi ce module
------------------
Le premier essai (experiments/01) appliquait un swing faible et uniforme
(0.12 de croche), un jitter gaussien indépendant note par note, et un kick/snare
posés pile sur la grille. Résultat : un groove "raide et bancal".

Ce que font VRAIMENT les bons producteurs boom-bap / lo-fi (J Dilla, MPC) :

1. SWING MARQUÉ sur les croches/double-croches faibles. La croche faible ne tombe
   pas à 0.5 du temps mais à `swing_ratio` (~0.60-0.66). C'est nettement plus
   prononcé que 0.5 + 0.06.

2. SNARE "laid-back" : la caisse claire arrive légèrement EN RETARD (+15 à +30 ms)
   par rapport à la grille. C'est ce retard volontaire et constant qui donne le
   feel relax/woozy. Le KICK, lui, reste pile ou très légèrement en avance, ce qui
   crée la tension caractéristique (kick devant / snare derrière).

3. VÉLOCITÉS EN MOTIF, pas en bruit. Un batteur joue des accents récurrents
   (downbeat fort, "et" plus faible) avec des ghost notes très creusées. On encode
   donc un *motif* de vélocités répété, et non un jitter aléatoire pur.

4. HUMANISATION FAIBLE et CORRÉLÉE. Le micro-décalage timing est petit (±5-12 ms)
   et on garde le *décalage intentionnel* (swing, laid-back) net : le random n'est
   qu'un grain fin par-dessus, pas le moteur du groove. Idem vélocité : petit grain.

5. GHOST NOTES de caisse claire : snares très faibles avant/après le backbeat, qui
   remplissent le groove sans le surcharger.

6. VARIATION par mesure : on ne répète pas 8 fois la mesure identique. De petites
   variations (ghost en plus, hat ouvert occasionnel, kick fantôme) gardent le
   morceau vivant. Pilotées par un RNG fourni → reproductible.

Conventions
-----------
- Temps en BEATS (noires), comme le moteur.
- Hauteurs MIDI : 36=kick, 38=snare, 42=closed hat, 46=open hat, 39=clap.
- Conversion ms→beats : beats = ms/1000 * tempo/60.
- Les fonctions retournent des objets `Note` du moteur (engine/song.py).

Le module est paramétrable : swing_ratio, snare_delay_ms, motifs de vélocité,
intensité de l'humanisation, etc. Tout passe par la dataclass `GrooveConfig`.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import List, Sequence

# accès au moteur (engine/song.py)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
from song import Note  # noqa: E402

# Identifiants MIDI des pièces de batterie
KICK = 36
SNARE = 38
CLAP = 39
HAT = 42       # closed hat
OPEN_HAT = 46


# ---------------------------------------------------------------------------
# Conversion temps
# ---------------------------------------------------------------------------

def ms_to_beats(ms: float, tempo: float) -> float:
    """Convertit des millisecondes en beats (noires) au tempo donné.

    beats = ms/1000 * tempo/60
    """
    return ms / 1000.0 * tempo / 60.0


# ---------------------------------------------------------------------------
# Swing
# ---------------------------------------------------------------------------

def swing_eighths(n: int, ratio: float = 0.62) -> List[float]:
    """Positions en beats de `n` croches avec swing.

    Une paire de croches occupe 1 beat (noire). En swing, la 1re croche (forte)
    garde sa place sur le temps, mais la 2e croche (faible) est repoussée :
    elle tombe à `ratio` du beat au lieu de 0.5.

    ratio=0.5  → pas de swing (croches égales).
    ratio=0.62 → swing marqué typique boom-bap (~62%).
    ratio=0.66 → triolet "hard swing".

    Renvoie une liste de positions en beats : [0.0, ratio, 1.0, 1+ratio, ...].
    """
    positions: List[float] = []
    for e in range(n):
        beat = e // 2          # à quelle noire appartient cette croche
        if e % 2 == 0:
            positions.append(float(beat))           # croche forte : sur le temps
        else:
            positions.append(beat + ratio)          # croche faible : retardée
    return positions


def swing_sixteenths(n: int, ratio: float = 0.58) -> List[float]:
    """Positions en beats de `n` double-croches avec swing.

    Une paire de double-croches occupe 0.5 beat. La 2e double-croche de chaque
    paire est repoussée à `ratio` de l'intervalle (au lieu de 0.5).
    ratio≈0.55-0.60 pour un swing de hats fins lo-fi.
    """
    positions: List[float] = []
    for s in range(n):
        pair = s // 2
        base = pair * 0.5
        if s % 2 == 0:
            positions.append(base)
        else:
            positions.append(base + 0.5 * ratio)
    return positions


# ---------------------------------------------------------------------------
# Configuration du groove
# ---------------------------------------------------------------------------

@dataclass
class GrooveConfig:
    """Tous les réglages du groove boom-bap, en un seul endroit.

    swing_ratio       : position de la croche faible des hats (0.5=droit, ~0.62=swing).
    snare_delay_ms    : retard "laid-back" de la caisse claire (positif = en retard).
    kick_delay_ms     : décalage du kick (négatif = légèrement en avance/punch).
    hat_subdiv        : 8 (croches) ou 16 (double-croches) pour les hats.
    hat_velocity      : MOTIF de vélocité des hats, répété cycliquement. Encode les
                        accents (forts sur le temps, faibles entre) — pas du random.
    sixteenth_swing   : swing appliqué aux double-croches si hat_subdiv=16.
    kick_vel / snare_vel : vélocités de base des frappes principales.
    ghost_snare_vel   : vélocité des ghost notes de caisse claire (très faibles).
    timing_jitter_ms  : amplitude du grain de timing humain (±, faible).
    vel_jitter        : amplitude du grain de vélocité humain (±, faible).
    open_hat_prob     : proba d'ouvrir un hat sur la dernière croche d'une mesure.
    ghost_kick_prob   : proba d'ajouter un kick fantôme (variation de mesure).
    extra_ghost_prob  : proba d'ajouter une ghost snare supplémentaire.
    """
    swing_ratio: float = 0.62
    snare_delay_ms: float = 22.0
    kick_delay_ms: float = -4.0
    hat_subdiv: int = 8
    sixteenth_swing: float = 0.57
    hat_velocity: Sequence[float] = field(
        default_factory=lambda: [0.62, 0.30, 0.46, 0.26, 0.55, 0.28, 0.42, 0.34]
    )
    kick_vel: float = 0.97
    snare_vel: float = 0.85
    ghost_snare_vel: float = 0.18
    timing_jitter_ms: float = 7.0
    vel_jitter: float = 0.04
    open_hat_prob: float = 0.22
    ghost_kick_prob: float = 0.30
    extra_ghost_prob: float = 0.35


# ---------------------------------------------------------------------------
# Humanisation (faible, corrélée — par-dessus le groove intentionnel)
# ---------------------------------------------------------------------------

def _humanize(start: float, vel: float, cfg: GrooveConfig, tempo: float, rng) -> tuple:
    """Ajoute un grain humain FAIBLE au timing et à la vélocité.

    Le décalage volontaire (swing, laid-back) est DÉJÀ dans `start`. Ici on ne
    rajoute qu'un petit grain pour éviter le côté machine, sans noyer le groove.
    """
    jitter_beats = ms_to_beats(cfg.timing_jitter_ms, tempo)
    # distribution triangulaire : concentrée près de 0, peu d'extrêmes → musical
    dt = rng.triangular(-jitter_beats, 0.0, jitter_beats)
    dv = rng.uniform(-cfg.vel_jitter, cfg.vel_jitter)
    s = max(0.0, start + dt)
    v = min(1.0, max(0.05, vel + dv))
    return s, v


# ---------------------------------------------------------------------------
# Construction d'une mesure boom-bap
# ---------------------------------------------------------------------------

def boom_bap_bar(bar_index: int, rng, cfg: GrooveConfig = None,
                 tempo: float = 75.0, bpbar: float = 4.0) -> List[Note]:
    """Construit UNE mesure de batterie boom-bap groovy → liste de Note.

    Pose :
      - kick : temps 1 + "et" du temps 3 (motif boom-bap classique), légèrement
        en avance (kick_delay_ms négatif) pour le punch.
      - snare : temps 2 et 4, LAID-BACK (snare_delay_ms en retard) → feel relax.
      - ghost snares : très faibles, autour des backbeats, pour le groove.
      - hats : croches (ou double-croches) SWINGUÉES, vélocités en MOTIF récurrent.
      - variations par mesure (pilotées par rng) : kick fantôme, ghost en plus,
        hat ouvert en fin de mesure.

    `bar_index` sert au déterminisme des variations ; `rng` est un Generator numpy
    fourni par l'appelant (reproductibilité).
    """
    if cfg is None:
        cfg = GrooveConfig()
    b0 = bar_index * bpbar
    snare_delay = ms_to_beats(cfg.snare_delay_ms, tempo)
    kick_delay = ms_to_beats(cfg.kick_delay_ms, tempo)
    notes: List[Note] = []

    # --- KICK : temps 1 + "et" du temps 3, devant la grille ---
    for kpos in (0.0, 2.5):
        s, v = _humanize(b0 + kpos + kick_delay, cfg.kick_vel, cfg, tempo, rng)
        notes.append(Note(KICK, s, 0.4, v))
    # kick fantôme occasionnel (variation) : juste avant le temps 3 ou sur le "et" du 4
    if rng.random() < cfg.ghost_kick_prob:
        kp = rng.choice([1.75, 3.5])
        s, v = _humanize(b0 + kp + kick_delay, cfg.kick_vel * 0.55, cfg, tempo, rng)
        notes.append(Note(KICK, s, 0.3, v))

    # --- SNARE : backbeats 2 et 4, en retard (laid-back) ---
    for spos in (1.0, 3.0):
        s, v = _humanize(b0 + spos + snare_delay, cfg.snare_vel, cfg, tempo, rng)
        notes.append(Note(SNARE, s, 0.3, v))

    # --- GHOST SNARES : très faibles, juste avant/après les backbeats ---
    ghost_positions = [1.75, 3.75]   # "et-a" menant au backbeat suivant
    if rng.random() < cfg.extra_ghost_prob:
        ghost_positions.append(2.25)
    for gp in ghost_positions:
        s, v = _humanize(b0 + gp + snare_delay, cfg.ghost_snare_vel, cfg, tempo, rng)
        notes.append(Note(SNARE, s, 0.2, v))

    # --- HI-HATS : swing + vélocités en motif ---
    if cfg.hat_subdiv == 16:
        positions = swing_sixteenths(16, cfg.sixteenth_swing)
        n_hats = 16
    else:
        positions = swing_eighths(8, cfg.swing_ratio)
        n_hats = 8
    motif = cfg.hat_velocity
    for i, pos in enumerate(positions):
        base_vel = motif[i % len(motif)]
        # dernière croche/double-croche de la mesure : hat ouvert occasionnel
        is_last = (i == n_hats - 1)
        pitch = HAT
        dur = 0.12
        if is_last and rng.random() < cfg.open_hat_prob:
            pitch = OPEN_HAT
            dur = 0.4
            base_vel = min(1.0, base_vel + 0.15)
        s, v = _humanize(b0 + pos, base_vel, cfg, tempo, rng)
        notes.append(Note(pitch, s, dur, v))

    return notes


def boom_bap_pattern(bars: int, rng, cfg: GrooveConfig = None,
                     tempo: float = 75.0, bpbar: float = 4.0) -> List[Note]:
    """Construit `bars` mesures de batterie boom-bap → liste de Note prête à poser.

    Enchaîne `boom_bap_bar` ; les variations par mesure viennent du `rng` partagé,
    donc reproductible si le Generator est seedé par l'appelant.
    """
    if cfg is None:
        cfg = GrooveConfig()
    notes: List[Note] = []
    for bar in range(bars):
        notes.extend(boom_bap_bar(bar, rng, cfg, tempo, bpbar))
    return notes
