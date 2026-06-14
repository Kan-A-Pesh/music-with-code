"""
Exp07 — Funk / disco : le groove est dans la BASSE et le POCKET (A/B/C).

But : valider/réfuter les 10 principes sur un genre où la BASSE est la star et où
le "pocket" (micro-timing serré, corrélé basse↔batterie) fait tout le groove. On
rend le MÊME morceau (8 mesures, ~114 BPM, vamp Em9↔A9 type funk modal/dorien) en
3 variantes — seule la méthode de composition/timing change.

  A — naïf      : basse en rng.choice pur (pas de syncope, pas de ghost, pas
                  d'ancrage), drums pile sur la grille (pas de swing, pas de
                  ghost, kick four-on-the-floor random), accords random, AUCUN
                  pocket. Raide et sans groove.
  B — principes : groove funk correct. Basse syncopée en doubles-croches, vivante
                  (sauts d'octave/quinte) MAIS ancrée sur la fondamentale au temps 1
                  (P5) et construite comme un MOTIF répété/varié (P6). Drums =
                  kick syncopé, backbeat ferme, hats 16e avec ghost+accents (P8),
                  micro-swing 0.55 (P9). Pocket : basse et kick partagent le MÊME
                  template de micro-timing (P8 corrélé).
  C — poussé    : syncope/slap exagérés, ghost notes plus denses, swing 0.575,
                  pocket plus marqué (laid-back plus net), stabs plus hachés.

LE TEST CENTRAL = P3. En mélodie lo-fi, 70-80% des mouvements sont conjoints.
La basse funk, elle, SAUTE énormément (octaves, quintes : le "boom" grave puis
la réponse aiguë). On encode donc explicitement ces sauts et on RAPPORTE si P3
tient encore. Voir la note d'analyse en fin de fichier / réponse finale.

Sorties :
  renders/07_funk_A_naif.wav
  renders/07_funk_B_principes.wav
  renders/07_funk_C_pousse.wav
  renders/07_funk_B.song.json
"""
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
sys.path.insert(0, os.path.join(HERE, "..", "knowledge"))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))

import numpy as np
import theory
from song import Song, Track, Note, FX
from render import render_to_wav, render_song
from groove import ms_to_beats, KICK, SNARE, HAT, OPEN_HAT, CLAP

R = lambda p: os.path.join(HERE, "..", "renders", p)

# ---------------------------------------------------------------------------
# Réglages communs A/B/C
# ---------------------------------------------------------------------------
TEMPO = 114.0          # funk serré ~110-118 BPM
BARS = 8
BPBAR = 4.0
SR_GRID = 0.25         # pas de la grille de doubles-croches (en beats)

# Harmonie : vamp funk 2 accords (peu d'harmonie, beaucoup de groove).
# Mi dorien : Em9  (i9)  <->  A9 (IV dom9, couleur dorienne).  2 mesures chacun.
ROOT_BASS = 40         # E2 (MIDI 40) — la fondamentale grave de la basse funk
EM9 = theory.chord(40, "min9")          # E G B D F#  (40 43 47 50 54)
A9  = [45 + i for i in [0, 4, 7, 10, 14]]  # dom9 manuel : A C# E G B (45 49 52 55 59)
PROG = [EM9, A9]                          # accord par BLOC de 2 mesures
SCALE = theory.SCALES["dorian"]          # E dorien pour les couleurs

# Quel accord à quelle mesure (vamp : 2 mesures Em9, 2 mesures A9, ...)
def chord_at_bar(bar: int):
    block = (bar // 2) % 2
    return PROG[block]

def root_at_bar(bar: int) -> int:
    """Fondamentale grave (MIDI) de l'accord de cette mesure."""
    return 40 if (bar // 2) % 2 == 0 else 45  # E2 ou A2(=45? A2=45) -> A en 45


# ---------------------------------------------------------------------------
# INSTRUMENTS (identiques A/B/C — seule la compo/timing change)
# ---------------------------------------------------------------------------
# Basse funk : FM grave, attaque rapide, decay court → "pluck" punchy/slap-like.
BASS_INSTR = {"type": "fm", "ratio": 1.0, "index": 2.4, "index_decay": 3.5,
              "a": 0.002, "d": 0.18, "s": 0.25, "r": 0.10, "amp": 0.95}
BASS_FX = [FX("saturate", {"drive": 1.6, "mix": 0.45}),
           FX("eq", {"highpass": 38, "lowpass": 4500}),
           FX("compressor", {"threshold_db": -14, "ratio": 3.5, "attack": 0.004,
                             "release": 0.10, "makeup_db": 3})]

# Guitare/clavier funk : stabs courts filtrés (synth saw court, "wah").
STAB_INSTR = {"type": "synth", "wave": "saw", "cutoff": 1700, "q": 1.4,
              "a": 0.004, "d": 0.10, "s": 0.0, "r": 0.06, "amp": 0.42,
              "voices": 2, "detune": 14}
STAB_FX = [FX("eq", {"highpass": 220, "lowpass": 5200}),
           FX("compressor", {"threshold_db": -18, "ratio": 4.0, "attack": 0.002,
                             "release": 0.08, "makeup_db": 2})]

# Horns / lead : synth saw "brass-like" punchy pour le call & response.
HORN_INSTR = {"type": "synth", "wave": "saw", "cutoff": 3000, "q": 0.7,
              "a": 0.012, "d": 0.12, "s": 0.55, "r": 0.12, "amp": 0.5,
              "voices": 3, "detune": 10}
HORN_FX = [FX("eq", {"highpass": 300, "lowpass": 6500}),
           FX("reverb", {"decay": 1.0, "mix": 0.12, "damp": 5500})]

DRUM_INSTR = {"type": "drums", "kick": {"f0": 130, "f1": 50, "amp_decay": 7},
              "snare": {"tone": 200, "noise_mix": 0.72}}


# ===========================================================================
#  POCKET — template de micro-timing partagé basse↔batterie (P8 corrélé)
# ===========================================================================
# Le "pocket" funk = un micro-décalage SYSTÉMATIQUE et CORRÉLÉ entre la basse et
# le kick (ils respirent ensemble), pas un jitter indépendant. On définit un
# offset (en ms) par instrument, converti en beats, + un micro-jitter borné.

def humanize(start, vel, rng, tempo, jitter_ms=6.0, vel_jitter=0.05):
    """Grain humain FAIBLE et borné (triangulaire), par-dessus le feel voulu."""
    jb = ms_to_beats(jitter_ms, tempo)
    dt = rng.triangular(-jb, 0.0, jb)
    dv = rng.uniform(-vel_jitter, vel_jitter)
    return max(0.0, start + dt), float(np.clip(vel + dv, 0.05, 1.0))


# ===========================================================================
#  A — NAÏF : on ignore délibérément les principes
# ===========================================================================
def build_A():
    rng = np.random.default_rng(42)

    # --- DRUMS naïfs : kick four-on-the-floor + un peu de random, snare pile,
    #     hats 16e plats (vélocité constante), AUCUN swing, AUCUN ghost. ---
    drums = Track("drums", dict(DRUM_INSTR)); drums.gain = 0.95
    for bar in range(BARS):
        b0 = bar * BPBAR
        for beat in (0.0, 1.0, 2.0, 3.0):                # four-on-the-floor (pas funk)
            drums.add(Note(KICK, b0 + beat, 0.4, 0.95))
        for beat in (1.0, 3.0):
            drums.add(Note(SNARE, b0 + beat, 0.3, 0.85))
        for i in range(16):                               # hats 16e, vél constante, pile
            drums.add(Note(HAT, b0 + i * 0.25, 0.1, 0.5))

    # --- BASSE naïve : rng.choice pur sur la grille 16e, pas de syncope voulue,
    #     pas de ghost, pas d'ancrage, vélocité constante. "Ça erre". ---
    bass = Track("bass", dict(BASS_INSTR)); bass.fx = list(BASS_FX); bass.gain = 0.95
    pool = theory.scale(40, "dorian", octaves=2)          # pool large -> gros sauts random
    for bar in range(BARS):
        b0 = bar * BPBAR
        for i in range(16):
            if rng.random() < 0.6:                        # densité ~ doubles random
                p = int(rng.choice(pool))
                bass.add(Note(p, b0 + i * 0.25, 0.22, 0.8))

    # --- STABS naïfs : accords random, positions random, pas de motif. ---
    stab = Track("stab", dict(STAB_INSTR)); stab.fx = list(STAB_FX); stab.gain = 0.8
    for bar in range(BARS):
        b0 = bar * BPBAR
        for i in range(16):
            if rng.random() < 0.25:
                ch = list(rng.choice([EM9, A9]))
                root = int(rng.choice(ch)) + 12
                for n in theory.chord(root, "dom7"):
                    stab.add(Note(n, b0 + i * 0.25, 0.2, 0.5))

    song = Song(tempo=TEMPO, key="E", scale="dorian", name="funk_A_naif")
    song.tracks = [drums, bass, stab]
    song.master_fx = MASTER_FX()
    return song


# ===========================================================================
#  B — PRINCIPES : groove funk correct
# ===========================================================================
# --- Pattern de basse funk encodé comme un MOTIF (P6) sur la grille 16e. ---
# Chaque entrée = (step_16e, degree_offset, vel, ghost?). degree_offset est un
# DEGRÉ relatif à la fondamentale dans l'octave de basse : 0 = fondamentale,
# +7 = octave (saut emblématique), +4/-3 = quinte/tierce, etc. On code la basse
# en degrés (P4) pour rester juste, mais on ASSUME les gros sauts (P3 → analyse).
#
# Motif "classique funk" : ancre grave sur le 1 (P5), puis octave-up syncopée,
# ghost notes, réponse en quinte. 16 steps par mesure.
#   step:  0    .    .    .    4    .    .    7    8    .   10    .   12    .   14   .
# On note les steps occupés ; les ghosts sont des notes très faibles entre.
BASS_MOTIF = [
    # (step, semitone_offset_from_root, vel, is_ghost)
    (0,   0,  1.00, False),   # 1 : FONDAMENTALE grave, ferme (ancrage P5)
    (2,   0,  0.30, True),    # ghost (slap mute)
    (3,  12,  0.85, False),   # "e-a" : OCTAVE up (saut emblématique)
    (4,   0,  0.45, False),   # retour grave
    (6,  12,  0.55, False),   # octave, syncope sur le "et" du 2
    (7,   0,  0.28, True),    # ghost
    (8,   7,  0.80, False),   # quinte (réponse), temps 3
    (10, 12,  0.60, False),   # octave syncopée
    (11,  0,  0.30, True),    # ghost
    (12,  0,  0.78, False),   # fondamentale, temps 4 (ré-ancre)
    (14, 15,  0.70, False),   # octave+tierce-min (couleur dorienne, aigu)
    (15,  0,  0.32, True),    # ghost menant à la mesure suivante
]

def _bass_motif_for_root(root_midi, motif):
    """Convertit le motif (offsets) en notes MIDI pour une fondamentale donnée."""
    return [(step, root_midi + off, vel, ghost) for (step, off, vel, ghost) in motif]


def funk_bass(rng, swing=0.55, pocket_ms=-6.0, ghost_density=1.0,
              vary=True):
    """Construit la piste de basse funk B/C.

    - swing : ratio de la 2e double-croche de chaque paire (0.5 droit).
    - pocket_ms : décalage systématique de la basse (corrélé au kick) — léger
      "devant" pour le punch funk.
    - ghost_density : multiplie la proba de garder les ghost notes.
    - vary : variation par mesure (P10) — fill/octave ajoutés toutes les 4 mesures.
    """
    bass = Track("bass", dict(BASS_INSTR)); bass.fx = list(BASS_FX); bass.gain = 0.95
    pocket = ms_to_beats(pocket_ms, TEMPO)

    for bar in range(BARS):
        b0 = bar * BPBAR
        root = root_at_bar(bar)
        notes = _bass_motif_for_root(root, BASS_MOTIF)

        # P10 : variation par mesure — toutes les 4e mesure, "turnaround" :
        # on densifie la fin (walk-up vers l'accord suivant).
        last_bar_of_block = (bar % 4 == 3)

        for (step, midi, vel, ghost) in notes:
            if ghost and rng.random() > ghost_density:
                continue
            # position avec micro-swing sur la 2e double-croche de chaque paire (P9)
            pos = step * 0.25
            if step % 2 == 1:
                pos = (step // 2) * 0.5 + 0.5 * swing
            dur = 0.16 if ghost else 0.22
            v = vel * (0.9 if ghost else 1.0)
            s, vv = humanize(b0 + pos + pocket, v, rng, TEMPO,
                             jitter_ms=5.0, vel_jitter=0.04)
            bass.add(Note(int(midi), s, dur, vv))

        # turnaround : walk-up chromatique/diatonique vers la fondamentale suivante
        if vary and last_bar_of_block:
            nxt_root = root_at_bar(bar + 1 if bar + 1 < BARS else 0)
            walk = [root, root + 5, root + 7, nxt_root + 12]
            for k, wmidi in enumerate(walk):
                pos = 3.0 + k * 0.25
                s, vv = humanize(b0 + pos + pocket, 0.7, rng, TEMPO,
                                 jitter_ms=5.0, vel_jitter=0.04)
                bass.add(Note(int(wmidi), s, 0.2, vv))
    return bass


def funk_drums(rng, swing=0.55, snare_ms=8.0, kick_ms=-6.0,
               ghost_density=1.0, open_hat_prob=0.25):
    """Batterie funk : kick SYNCOPÉ (pas four-on-floor), backbeat ferme 2&4,
    hats 16e avec ghost+accents, micro-swing léger. Le kick partage le 'pocket'
    de la basse (kick_ms ~ pocket_ms) → groove corrélé (P8)."""
    drums = Track("drums", dict(DRUM_INSTR)); drums.gain = 0.95
    snare_d = ms_to_beats(snare_ms, TEMPO)
    kick_d = ms_to_beats(kick_ms, TEMPO)

    # motif d'accents des hats (P8 : vélocité en motif métrique, pas du random)
    hat_motif = [0.62, 0.28, 0.46, 0.30, 0.58, 0.26, 0.44, 0.32,
                 0.60, 0.28, 0.46, 0.30, 0.56, 0.26, 0.42, 0.34]
    # kick funk syncopé : 1, le "a" du 1, le "et" du 2, le "a" du 3 (steps)
    kick_steps = [0, 3, 6, 11]
    ghost_kick_steps = [10, 14]

    for bar in range(BARS):
        b0 = bar * BPBAR

        # --- KICK syncopé, pocket (devant) ---
        for st in kick_steps:
            pos = st * 0.25
            if st % 2 == 1:
                pos = (st // 2) * 0.5 + 0.5 * swing
            s, v = humanize(b0 + pos + kick_d, 0.96, rng, TEMPO, jitter_ms=5.0)
            drums.add(Note(KICK, s, 0.4, v))
        for st in ghost_kick_steps:
            if rng.random() < 0.4 * ghost_density:
                pos = st * 0.25
                if st % 2 == 1:
                    pos = (st // 2) * 0.5 + 0.5 * swing
                s, v = humanize(b0 + pos + kick_d, 0.55, rng, TEMPO, jitter_ms=5.0)
                drums.add(Note(KICK, s, 0.3, v))

        # --- SNARE backbeat 2 & 4, FERME, légèrement laid-back ---
        for beat in (1.0, 3.0):
            s, v = humanize(b0 + beat + snare_d, 0.9, rng, TEMPO, jitter_ms=4.0)
            drums.add(Note(SNARE, s, 0.3, v))
        # ghost snares funk (le "chick" de caisse) sur certains 16e
        for st in (5, 7, 13, 15):
            if rng.random() < 0.5 * ghost_density:
                pos = st * 0.25
                if st % 2 == 1:
                    pos = (st // 2) * 0.5 + 0.5 * swing
                s, v = humanize(b0 + pos + snare_d, 0.2, rng, TEMPO, jitter_ms=4.0)
                drums.add(Note(SNARE, s, 0.2, v))

        # --- HI-HATS 16e, swing léger, vélocités en motif, ghost "chick" ---
        for st in range(16):
            pos = st * 0.25
            if st % 2 == 1:
                pos = (st // 2) * 0.5 + 0.5 * swing
            base_vel = hat_motif[st % len(hat_motif)]
            pitch, dur = HAT, 0.1
            # open hat sur certains offbeats (le "tss" funky)
            if st in (6, 14) and rng.random() < open_hat_prob:
                pitch, dur = OPEN_HAT, 0.35
                base_vel = min(1.0, base_vel + 0.12)
            s, v = humanize(b0 + pos, base_vel, rng, TEMPO, jitter_ms=4.0,
                            vel_jitter=0.05)
            drums.add(Note(pitch, s, dur, v))
    return drums


def funk_stabs(rng, swing=0.55, chop=1.0):
    """Stabs d'accords funk : courts, syncopés, 7e/9e, en MOTIF (P6) + variation.
    chop>1 = plus hachés/denses (pour C)."""
    stab = Track("stab", dict(STAB_INSTR)); stab.fx = list(STAB_FX); stab.gain = 0.85

    # motif rythmique de stabs (steps 16e), syncopé sur les contretemps (le "wah")
    base_steps = [2, 3, 6, 10, 11, 14]
    extra_steps = [7, 13]   # ajoutés quand chop>1

    for bar in range(BARS):
        b0 = bar * BPBAR
        ch = chord_at_bar(bar)
        # voicing aigu : on monte l'accord d'une octave, top 4 notes (couleur 9e)
        voiced = sorted(set([n + 12 for n in ch]))[-4:]

        steps = list(base_steps)
        if chop > 1.0:
            steps += extra_steps
        # P10 : variation par mesure — retire un stab certaines mesures (respiration P7)
        if bar % 4 == 2:
            steps = steps[:-1]

        for st in steps:
            pos = st * 0.25
            if st % 2 == 1:
                pos = (st // 2) * 0.5 + 0.5 * swing
            # léger strum (P8 : un humain ne plaque pas les notes pile ensemble)
            for j, n in enumerate(voiced):
                strum = ms_to_beats(2.5 * j, TEMPO)
                s, v = humanize(b0 + pos + strum, 0.5, rng, TEMPO,
                                jitter_ms=4.0, vel_jitter=0.05)
                stab.add(Note(int(n), s, 0.14, v))
    return stab


def funk_horns(rng, swing=0.55):
    """Riff de cuivres court & punchy, en CALL & RESPONSE avec la basse (P6).
    Un motif court répété/varié, posé sur les 'trous' laissés par la basse."""
    horn = Track("horn", dict(HORN_INSTR)); horn.fx = list(HORN_FX); horn.gain = 0.55

    # motif de riff en degrés dorien (E dorien), réponse aux phrases de basse.
    # cellule : 5 notes courtes répondant en fin de mesure (steps ~ 8..15)
    # degrés dorien depuis E (40) : 0=E 1=F# 2=G 3=A 4=B 5=C# 6=D
    cell_deg = [4, 6, 7, 6, 4]        # B D E D B (motif "stinger")
    cell_steps = [8, 9, 10, 12, 14]

    for bar in range(BARS):
        # horns ne jouent que dans certaines mesures (P7 respiration / call&resp) :
        # ils RÉPONDENT mesures 2,4 du bloc (pas tout le temps).
        if bar % 2 == 0:
            continue
        b0 = bar * BPBAR
        root = root_at_bar(bar)

        # P6 : varie la cellule selon le bloc (transpose vers l'accord courant)
        transpose = 0 if root == 40 else 5   # suit le mouvement Em->A
        for deg, st in zip(cell_deg, cell_steps):
            midi = root + 24 + SCALE[deg % len(SCALE)] + 12 * (deg // len(SCALE)) + transpose
            pos = st * 0.25
            if st % 2 == 1:
                pos = (st // 2) * 0.5 + 0.5 * swing
            s, v = humanize(b0 + pos, 0.6, rng, TEMPO, jitter_ms=5.0, vel_jitter=0.05)
            horn.add(Note(int(midi), s, 0.16, v))
    return horn


def build_B():
    rng = np.random.default_rng(7)
    song = Song(tempo=TEMPO, key="E", scale="dorian", name="funk_B_principes")
    song.tracks = [
        funk_drums(rng, swing=0.55, snare_ms=8.0, kick_ms=-6.0,
                   ghost_density=1.0, open_hat_prob=0.25),
        funk_bass(rng, swing=0.55, pocket_ms=-6.0, ghost_density=1.0, vary=True),
        funk_stabs(rng, swing=0.55, chop=1.0),
        funk_horns(rng, swing=0.55),
    ]
    song.master_fx = MASTER_FX()
    return song


def build_C():
    rng = np.random.default_rng(7)
    song = Song(tempo=TEMPO, key="E", scale="dorian", name="funk_C_pousse")
    # syncope/slap exagérés : swing plus marqué, ghosts plus denses, pocket plus net
    song.tracks = [
        funk_drums(rng, swing=0.575, snare_ms=12.0, kick_ms=-9.0,
                   ghost_density=1.5, open_hat_prob=0.40),
        funk_bass(rng, swing=0.575, pocket_ms=-9.0, ghost_density=1.4, vary=True),
        funk_stabs(rng, swing=0.575, chop=1.6),
        funk_horns(rng, swing=0.575),
    ]
    song.master_fx = MASTER_FX()
    return song


def MASTER_FX():
    return [
        FX("compressor", {"threshold_db": -13, "ratio": 2.6, "attack": 0.008,
                          "release": 0.11, "makeup_db": 3}),
        FX("saturate", {"drive": 1.2, "mix": 0.25}),
        FX("eq", {"highpass": 32, "lowpass": 15000}),
    ]


# ===========================================================================
#  Analyse P3 : combien la basse funk SAUTE-t-elle vraiment ?
# ===========================================================================
def analyze_bass_intervals(track: Track, label: str):
    """Calcule la proportion de mouvements conjoints (<=2 demi-tons) vs sauts
    dans la ligne de basse, pour confronter P3 (70-80% conjoint en lo-fi)."""
    notes = sorted([e for e in track.events if isinstance(e, Note)],
                   key=lambda n: n.start)
    if len(notes) < 2:
        return
    steps = 0; leaps = 0; octaves = 0; total = 0
    for a, b in zip(notes, notes[1:]):
        iv = abs(b.pitch - a.pitch)
        total += 1
        if iv <= 2:
            steps += 1
        else:
            leaps += 1
            if iv >= 12:
                octaves += 1
    print(f"  [{label}] basse : {total} transitions | "
          f"conjoint(<=2st)={steps} ({100*steps/total:.0f}%) | "
          f"sauts={leaps} ({100*leaps/total:.0f}%) | dont octaves+={octaves}")


def peak_check(song: Song, label: str) -> float:
    audio = render_song(song)
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    print(f"  {label:>9s} : peak={peak:.3f}  samples={audio.size}")
    return peak


if __name__ == "__main__":
    A = build_A(); B = build_B(); C = build_C()

    print("Analyse P3 (sauts de basse funk) :")
    analyze_bass_intervals(A.track("bass"), "A naif ")
    analyze_bass_intervals(B.track("bass"), "B princ")
    analyze_bass_intervals(C.track("bass"), "C pousse")

    print("\nSanity (peak > 0, render normalise a 0.89) :")
    pA = peak_check(A, "A_naif"); pB = peak_check(B, "B_principes"); pC = peak_check(C, "C_pousse")

    render_to_wav(A, R("07_funk_A_naif.wav"))
    render_to_wav(B, R("07_funk_B_principes.wav"))
    render_to_wav(C, R("07_funk_C_pousse.wav"))
    B.save(R("07_funk_B.song.json"))

    print("\nWAV :")
    for p in ("07_funk_A_naif.wav", "07_funk_B_principes.wav", "07_funk_C_pousse.wav"):
        print("  renders/" + p)
    print("  renders/07_funk_B.song.json")
    ok = all(0 < p < 0.999 for p in (pA, pB, pC))
    print("OK" if ok else "ATTENTION : peak hors plage")
