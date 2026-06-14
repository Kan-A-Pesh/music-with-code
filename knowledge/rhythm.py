"""
rhythm.py — Transformations rythmiques réutilisables (capitalisation exp12).

Pourquoi ce module
------------------
L'expérience 12 (`experiments/12_tension_rythmique.py`) a prouvé À L'OREILLE que
le **placement temporel seul** (mêmes hauteurs partout) crée de la tension et du
groove. La tension rythmique naît de la **contradiction avec la pulsation
attendue** : l'oreille prédit où tombe le prochain accent ; jouer ailleurs tend,
retomber sur la grille résout. (cf. `tension_les_trois_piliers.md`, Pilier 3.)

Ce fichier généralise les mécanismes testés en fonctions PURES, paramétrables et
documentées, applicables à n'importe quelle liste de `Note` (ou de positions) :
syncope, push/anticipation, laid-back, hémiole, break, density-accel,
displacement, plus une humanisation corrélée.

LA LEÇON CLÉ (à ne jamais oublier)
----------------------------------
Dans exp12, le **laid-back « nu »** (tout en retard de +0.09 beat, vélocités
identiques) a sonné « étrange/plat/mécanique ». Diagnostic :

> **timing-shift et velocity-pattern sont INDISSOCIABLES.** Un feel (laid-back,
> push, syncope) ne se réduit PAS à un décalage temporel — il a besoin du
> **contraste de vélocité** (accents forts/faibles en motif). Décaler le timing
> sans toucher aux vélocités sonne machine, pas humain.

→ Conséquence appliquée ici : **toute fonction qui déplace le timing ajuste aussi
la vélocité** (elle accentue les notes qui deviennent saillantes — contretemps,
notes anticipées, têtes de groupe — et dé-accentue le reste). C'est ce contraste
qui « fait » le groove, pas le décalage seul.

Conventions
-----------
- Temps en BEATS (noires), comme le moteur (`engine/song.py`).
- `bpbar` = beats par mesure (4.0 par défaut, mesure en 4/4).
- Fonctions PURES : elles ne mutent JAMAIS l'entrée, elles retournent de
  nouvelles `Note` (copie via `_copy`). On peut donc chaîner les transformations.
- Vélocité bornée à [0.05, 1.0]. Timing borné à >= 0.0.
- L'aléatoire passe par un `rng` (numpy Generator) fourni par l'appelant →
  reproductible. `ms_to_beats` repris de l'esprit de `groove.py`.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import List, Sequence, Optional

import numpy as np

# accès au moteur (engine/song.py)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
from song import Note  # noqa: E402


# ---------------------------------------------------------------------------
# Utilitaires de base
# ---------------------------------------------------------------------------

def ms_to_beats(ms: float, tempo: float) -> float:
    """Convertit des millisecondes en beats (noires) au tempo donné.

    beats = ms/1000 * tempo/60
    """
    return ms / 1000.0 * tempo / 60.0


def _clamp_vel(v: float) -> float:
    """Borne une vélocité dans [0.05, 1.0] (jamais nulle, jamais > 1)."""
    return min(1.0, max(0.05, v))


def _copy(n: Note, start: float = None, vel: float = None,
          dur: float = None, pitch: int = None) -> Note:
    """Copie une Note en remplaçant éventuellement quelques champs.

    Garantit la PURETÉ : on ne touche jamais la Note d'entrée.
    Le timing est borné à >= 0, la vélocité à [0.05, 1.0].
    """
    s = n.start if start is None else max(0.0, start)
    v = n.vel if vel is None else _clamp_vel(vel)
    d = n.dur if dur is None else dur
    p = n.pitch if pitch is None else pitch
    return Note(p, s, d, v)


def _phase_in_bar(start: float, bpbar: float) -> float:
    """Position d'un beat absolu À L'INTÉRIEUR de sa mesure (dans [0, bpbar))."""
    return start % bpbar


def _is_offbeat(start: float, bpbar: float, tol: float = 1e-6) -> bool:
    """Vrai si la note tombe sur un contretemps (le « et » : demi-temps impair).

    On regarde la phase dans la mesure : un offbeat de croche est à *.5 d'un temps
    entier (0.5, 1.5, 2.5, ...). On reste tolérant aux micro-décalages.
    """
    phase = _phase_in_bar(start, bpbar)
    frac = phase - np.floor(phase)
    return abs(frac - 0.5) < 0.125 + tol  # fenêtre autour du « et »


# ---------------------------------------------------------------------------
# Configuration optionnelle (factorisation)
# ---------------------------------------------------------------------------

@dataclass
class RhythmConfig:
    """Réglages partagés des transformations rythmiques.

    accent_boost     : gain de vélocité ajouté aux notes saillantes (contretemps
                       syncopés, notes anticipées, têtes de groupe d'hémiole...).
    deaccent_cut     : retrait de vélocité sur les notes dé-accentuées (temps
                       forts vidés au profit des contretemps, p.ex.).
    laidback_contrast: amplitude du motif fort/faible appliqué en laid-back (la
                       correction du bug exp12 : retard SANS ce contraste = plat).
    push_eighth      : durée d'une anticipation « push » par défaut (1 croche).
    jitter_ms        : amplitude du grain de timing humain (triangulaire, borné).
    vel_jitter       : amplitude du grain de vélocité humain.
    """
    accent_boost: float = 0.22
    deaccent_cut: float = 0.18
    laidback_contrast: float = 0.25
    push_eighth: float = 0.5
    jitter_ms: float = 8.0
    vel_jitter: float = 0.04


# ---------------------------------------------------------------------------
# 1 — SYNCOPE : déplacer les accents vers les contretemps
# ---------------------------------------------------------------------------

def syncopate(notes: Sequence[Note], bpbar: float = 4.0, strength: float = 1.0,
              cfg: Optional[RhythmConfig] = None) -> List[Note]:
    """Déplace les accents des temps forts vers les contretemps (le « et »).

    Mécanique (exp12, cas 01) : le groove de syncope ne vient PAS d'un déplacement
    temporel mais d'un **renversement de l'accentuation**. On laisse les notes en
    place et on inverse le contraste de vélocité :
      - les notes sur CONTRETEMPS (le « et ») sont ACCENTUÉES (vélocité +),
      - les notes sur TEMPS FORT sont DÉ-ACCENTUÉES (vélocité −).
    C'est ce contraste qui fait que l'oreille « entend » l'accent là où elle ne
    l'attend pas → tension/groove. `strength` (0..1) dose l'effet (0 = inchangé).

    Retourne de nouvelles Note (pur). Les hauteurs/positions/durées sont
    conservées : seule la vélocité change, conformément à la leçon « le contraste
    de vélocité EST le groove ».
    """
    if cfg is None:
        cfg = RhythmConfig()
    out: List[Note] = []
    for n in notes:
        if _is_offbeat(n.start, bpbar):
            v = n.vel + cfg.accent_boost * strength
        else:
            v = n.vel - cfg.deaccent_cut * strength
        out.append(_copy(n, vel=v))
    return out


# ---------------------------------------------------------------------------
# 2 — PUSH / ANTICIPATION : avancer certaines notes (urgence)
# ---------------------------------------------------------------------------

def push(notes: Sequence[Note], amount_beats: float = 0.5, bpbar: float = 4.0,
         which: str = "downbeats", cfg: Optional[RhythmConfig] = None) -> List[Note]:
    """Avance certaines notes d'`amount_beats` (typiquement 1 croche = 0.5) AVANT
    le temps → sensation d'urgence, d'élan « en avant » (exp12, cas 02).

    `which` choisit les notes anticipées :
      - "downbeats" : seules les notes sur un temps fort entier (0,1,2,3) sont
        avancées (pose sur le « et » précédent).
      - "all"       : toutes les notes sont avancées.

    INDISSOCIABILITÉ TIMING/VÉLOCITÉ : une note anticipée devient saillante (elle
    « pousse »), on l'ACCENTUE donc (vélocité +accent_boost). Avancer sans
    accentuer sonnerait mou ; l'accent matérialise l'urgence.

    Pur. Les notes avancées sous 0.0 sont bornées à 0.0.
    """
    if cfg is None:
        cfg = RhythmConfig()
    out: List[Note] = []
    for n in notes:
        phase = _phase_in_bar(n.start, bpbar)
        on_downbeat = abs(phase - round(phase)) < 1e-6
        do = (which == "all") or (which == "downbeats" and on_downbeat)
        if do:
            out.append(_copy(n, start=n.start - amount_beats,
                             vel=n.vel + cfg.accent_boost))
        else:
            out.append(_copy(n))
    return out


# alias sémantique
def anticipate(notes: Sequence[Note], amount_beats: float = 0.5, bpbar: float = 4.0,
               which: str = "downbeats", cfg: Optional[RhythmConfig] = None) -> List[Note]:
    """Synonyme de `push` (vocabulaire « anticipation »)."""
    return push(notes, amount_beats, bpbar, which, cfg)


# ---------------------------------------------------------------------------
# 3 — LAID-BACK : retarder AVEC un motif de vélocité (correction du bug exp12)
# ---------------------------------------------------------------------------

def laid_back(notes: Sequence[Note], delay_beats: float = 0.04,
              velocity_contrast: float = 0.25, bpbar: float = 4.0) -> List[Note]:
    """Retarde le timing de `delay_beats` MAIS applique un motif de vélocité
    fort/faible. C'est la correction directe du bug exp12.

    ⚠️ LEÇON exp12 (cas 03) — NE JAMAIS RETARDER SANS CONTRASTE DE VÉLOCITÉ.
    Le laid-back « nu » (tout en retard, vélocités égales) a sonné plat/mécanique.
    Le feel relax vient du COUPLE : léger retard + dynamique fort/faible. Ici on
    applique donc systématiquement les deux :
      - retard constant `delay_beats` (~0.03–0.10 beat) sur tout,
      - motif métrique de vélocité : les notes sur TEMPS FORT entier gardent/gagnent
        de la vélocité (+velocity_contrast/2), les notes entre les temps en perdent
        (−velocity_contrast/2). Le contraste donne la respiration humaine.

    `velocity_contrast` est l'amplitude crête-à-crête du motif (0 = interdit dans
    l'esprit de la leçon : on laisse passer mais ce serait revenir au bug).

    Pur.
    """
    out: List[Note] = []
    half = velocity_contrast / 2.0
    for n in notes:
        phase = _phase_in_bar(n.start, bpbar)
        on_strong = abs(phase - round(phase)) < 1e-6
        dv = +half if on_strong else -half
        out.append(_copy(n, start=n.start + delay_beats, vel=n.vel + dv))
    return out


# ---------------------------------------------------------------------------
# 4 — HÉMIOLE : grouper en 3 sur une métrique en 4 (3 contre 4)
# ---------------------------------------------------------------------------

def hemiola(bars: int = 1, bpbar: float = 4.0, unit: float = 0.5,
            base_vel: float = 0.6, accent: float = 0.25,
            pitch: int = 60, dur: float = 0.25) -> List[Note]:
    """Génère des positions/Note groupées en 3 sur une métrique en 4 (3-contre-4).

    Mécanique (exp12, cas 04) : on pose un événement tous les `3 * unit` beats
    (avec `unit`=0.5, soit toutes les 1.5 noires : 0, 1.5, 3.0, 4.5, ...). Sur une
    mesure de 4 temps, ce cycle de 1.5 « roule » contre la pulsation → tension.

    Chaque TÊTE de groupe de 3 est ACCENTUÉE (vélocité base+accent) — sans cet
    accent la grille en 3 ne s'entend pas (toujours : timing structure + vélocité
    qui la souligne). Les positions intermédiaires éventuelles restent à base_vel.

    Ici chaque pas du cycle EST une tête (une note par groupe de 3 unités), donc
    toutes les notes générées sont des têtes accentuées : on accentue la première
    de chaque mesure un peu plus pour ancrer le « 1 ».

    Retourne une liste de Note (génératrice, pas une transformation). `pitch`/`dur`
    sont indicatifs ; l'appelant peut remapper les hauteurs.
    """
    out: List[Note] = []
    step = 3 * unit
    total = bars * bpbar
    pos = 0.0
    idx = 0
    while pos < total - 1e-9:
        # tête de groupe : accentuée ; le tout début de mesure encore un peu plus
        is_bar_head = abs((pos % bpbar)) < 1e-6
        v = base_vel + accent + (0.08 if is_bar_head else 0.0)
        out.append(Note(pitch, pos, dur, _clamp_vel(v)))
        pos += step
        idx += 1
    return out


# ---------------------------------------------------------------------------
# 5 — BREAK : trouer une mesure (le « drop »)
# ---------------------------------------------------------------------------

def break_section(notes: Sequence[Note], bar_to_silence: int, bpbar: float = 4.0,
                  crash: bool = True, crash_pitch: int = 49,
                  crash_lead_beats: float = 0.5, crash_vel: float = 0.6) -> List[Note]:
    """Crée un trou/silence sur une mesure entière → le « drop » (exp12, cas 05).

    Retire toutes les notes dont le `start` tombe dans la mesure `bar_to_silence`
    (intervalle [bar*bpbar, (bar+1)*bpbar)). La tension vient de la suspension du
    temps ; la reprise après le trou résout.

    Si `crash=True`, on conserve/ajoute un crash juste AVANT le trou (en fin de la
    mesure précédente, à `crash_lead_beats` avant le downbeat du trou) pour
    marquer la cassure — geste classique de transition vers un break.

    Pur. Retourne les notes survivantes (+ le crash éventuel).
    """
    b_start = bar_to_silence * bpbar
    b_end = b_start + bpbar
    out: List[Note] = []
    for n in notes:
        if b_start - 1e-9 <= n.start < b_end - 1e-9:
            continue  # note dans la mesure trouée → supprimée
        out.append(_copy(n))
    if crash and bar_to_silence > 0:
        crash_pos = b_start - crash_lead_beats
        out.append(Note(crash_pitch, max(0.0, crash_pos), 0.4, _clamp_vel(crash_vel)))
    return out


# ---------------------------------------------------------------------------
# 6 — DENSITY ACCEL : densité qui accélère (montée de tension)
# ---------------------------------------------------------------------------

def density_accelerate(pitches: Sequence[int], bars: int = 4, bpbar: float = 4.0,
                       subdivisions: Optional[Sequence[int]] = None,
                       base_vel: float = 0.55, ramp: float = 0.25,
                       accent_head: float = 0.15, dur: float = 0.2) -> List[Note]:
    """Génère des Note dont la DENSITÉ accélère sur `bars` mesures (exp12, cas 06).

    À chaque mesure on subdivise plus finement : `subdivisions[bar]` événements
    régulièrement répartis dans la mesure (par défaut [2, 4, 8, 16] → demi-temps,
    temps, croches, doubles-croches : croches→doubles→triples au sens « de plus en
    plus dense »). Chaque événement empile toutes les `pitches` (un « stab »).

    Montée de tension cohérente avec le contour d'énergie : on RAMPE aussi la
    vélocité globale de `base_vel` (mesure 0) à `base_vel+ramp` (dernière mesure),
    et on ACCENTUE la tête de chaque temps (`accent_head`) pour que l'accélération
    s'entende (densité + dynamique, toujours couplées).

    `subdivisions` doit avoir au moins `bars` éléments ; sinon le dernier est
    réutilisé. Retourne une liste de Note (génératrice).
    """
    if subdivisions is None:
        subdivisions = [2, 4, 8, 16]
    out: List[Note] = []
    denom = max(1, bars - 1)
    for bar in range(bars):
        sub = subdivisions[bar] if bar < len(subdivisions) else subdivisions[-1]
        bar_vel = base_vel + ramp * (bar / denom)
        b0 = bar * bpbar
        for i in range(sub):
            pos = b0 + (i / sub) * bpbar
            # accent sur les têtes de temps entier
            on_beat = abs(((pos - b0) % 1.0)) < 1e-6
            v = bar_vel + (accent_head if on_beat else 0.0)
            for p in pitches:
                out.append(Note(p, pos, dur, _clamp_vel(v)))
    return out


# ---------------------------------------------------------------------------
# 7 — DISPLACEMENT : décaler un motif puis le recaler (tension → résolution)
# ---------------------------------------------------------------------------

def displace(notes: Sequence[Note], shift_beats: float = 0.5,
             bars_to_shift: Sequence[int] = (1, 2), bpbar: float = 4.0,
             cfg: Optional[RhythmConfig] = None) -> List[Note]:
    """Décale les notes des mesures `bars_to_shift` de `shift_beats`, puis les
    autres mesures restent en place → tension (motif déplacé) puis résolution
    (retour sur la grille). (exp12, cas 07.)

    Le décalage reste DANS la mesure (modulo bpbar) pour que le motif « roule »
    contre la pulsation sans déborder. INDISSOCIABILITÉ : une note déplacée tombe
    à un endroit inattendu → on l'ACCENTUE légèrement (accent_boost) pendant les
    mesures décalées, pour que l'oreille sente le frottement ; au retour sur la
    grille les vélocités d'origine reviennent (la résolution s'entend par le
    relâchement de l'accent autant que par le recalage).

    Pur.
    """
    if cfg is None:
        cfg = RhythmConfig()
    out: List[Note] = []
    shift_set = set(bars_to_shift)
    for n in notes:
        bar = int(n.start // bpbar)
        if bar in shift_set:
            phase = _phase_in_bar(n.start, bpbar)
            new_phase = (phase + shift_beats) % bpbar
            new_start = bar * bpbar + new_phase
            out.append(_copy(n, start=new_start, vel=n.vel + cfg.accent_boost * 0.6))
        else:
            out.append(_copy(n))
    return out


# ---------------------------------------------------------------------------
# 8 — HUMANIZE : micro-jitter corrélé + vélocités en motif métrique (P8)
# ---------------------------------------------------------------------------

def humanize(notes: Sequence[Note], timing_ms: float = 8.0,
             vel_pattern: Optional[Sequence[float]] = None, tempo: float = 100.0,
             bpbar: float = 4.0, rng: Optional[np.random.Generator] = None) -> List[Note]:
    """Humanisation CORRÉLÉE : micro-jitter de timing borné + vélocités en motif
    métrique. Reprend l'esprit de `groove.py` (P8).

    Deux ingrédients, conformes à la leçon « timing + vélocité indissociables » :
      1. TIMING : petit grain aléatoire, distribution TRIANGULAIRE (concentrée près
         de 0, peu d'extrêmes → musical), borné à ±`timing_ms`. Pas de gaussienne
         large qui disperserait. Le décalage intentionnel déjà présent dans les
         `start` est conservé : ce grain n'est qu'un voile fin par-dessus.
      2. VÉLOCITÉ : un MOTIF métrique répété (pas du bruit). `vel_pattern` est
         indexé par la position en croches dans la mesure (sous-temps = start*2 %
         len). Par défaut un motif fort/faible classique. On AJOUTE ce motif
         (centré sur 0) à la vélocité existante + un grain fin.

    `rng` (numpy Generator) requis pour le déterminisme ; créé par défaut si None.
    Pur.
    """
    if rng is None:
        rng = np.random.default_rng(0)
    if vel_pattern is None:
        # motif de croches : fort sur les temps, faible sur les « et »
        vel_pattern = [0.10, -0.06, 0.04, -0.06, 0.08, -0.06, 0.02, -0.06]
    jitter_beats = ms_to_beats(timing_ms, tempo)
    out: List[Note] = []
    for n in notes:
        dt = rng.triangular(-jitter_beats, 0.0, jitter_beats)
        # index de croche dans la mesure
        eighth_idx = int(round(_phase_in_bar(n.start, bpbar) * 2)) % len(vel_pattern)
        dv = vel_pattern[eighth_idx] + rng.uniform(-0.02, 0.02)
        out.append(_copy(n, start=n.start + dt, vel=n.vel + dv))
    return out


# ---------------------------------------------------------------------------
# Self-test : crée des Note, applique chaque transfo, imprime un résumé.
# ---------------------------------------------------------------------------

def _summary(name: str, before: Sequence[Note], after: Sequence[Note]) -> None:
    def rng_vals(ns, attr):
        vals = [getattr(n, attr) for n in ns]
        return (min(vals), max(vals)) if vals else (None, None)
    vmin, vmax = rng_vals(after, "vel")
    smin, smax = rng_vals(after, "start")
    print(f"  {name:16s} | notes {len(before):2d}->{len(after):2d} "
          f"| vel [{vmin:.2f}, {vmax:.2f}] "
          f"| start [{smin:.2f}, {smax:.2f}]")


if __name__ == "__main__":
    BPBAR = 4.0
    BARS = 4
    cfg = RhythmConfig()

    # Motif de test : une note par demi-temps sur 4 mesures, vélocité plate 0.7.
    test: List[Note] = []
    for bar in range(BARS):
        for k in range(8):  # 8 croches par mesure
            test.append(Note(60, bar * BPBAR + k * 0.5, 0.25, 0.7))

    print("Self-test rhythm.py (motif plat : 8 croches/mesure, 4 mesures, vel=0.70)")
    print(f"  {'BASELINE':16s} | notes {len(test)} | vel plat 0.70")
    print("-" * 72)

    _summary("syncopate", test, syncopate(test, BPBAR, strength=1.0, cfg=cfg))
    _summary("push", test, push(test, 0.5, BPBAR, "downbeats", cfg))
    _summary("anticipate", test, anticipate(test, 0.5, BPBAR, "downbeats", cfg))
    _summary("laid_back", test, laid_back(test, 0.04, 0.25, BPBAR))

    hem = hemiola(bars=BARS, bpbar=BPBAR)
    _summary("hemiola(gen)", hem, hem)

    _summary("break_section", test, break_section(test, 2, BPBAR, crash=True))

    dens = density_accelerate([60, 64, 67], bars=BARS, bpbar=BPBAR)
    _summary("density_accel", dens, dens)

    _summary("displace", test, displace(test, 0.5, (1, 2), BPBAR, cfg))

    rng = np.random.default_rng(42)
    _summary("humanize", test, humanize(test, 8.0, None, tempo=100.0,
                                        bpbar=BPBAR, rng=rng))

    # vérif de pureté : l'entrée n'a pas bougé
    assert all(n.vel == 0.7 for n in test), "PURETÉ VIOLÉE : l'entrée a été mutée !"
    print("-" * 72)
    print("  Pureté OK (entrée inchangée). Toutes les transfos passent.")
