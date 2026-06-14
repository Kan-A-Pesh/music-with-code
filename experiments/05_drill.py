"""
Exp05 — Drill / trap (UK/NY) : A naïf vs B principes vs C poussé.

Genre : drill sombre, 142 BPM ressenti en DEMI-TEMPS. Signatures à valider :
  - 808 GLISSÉ (P5) : suit la fondamentale des accords et GLISSE entre les notes
    (slides). Notes longues qui se chevauchent (legato). C'est LA basse + le sub.
  - HI-HATS doubles-croches + ROLLS (P8) + swing SUR LES DOUBLES (P9, subtil).
  - KICK syncopé déclenchant le 808 ; SNARE/CLAP sur le TEMPS 3 (demi-temps).
  - DARK MELODY phrygienne/mineure harmonique, registre aigu en contraste (P1-7).
  - Mood espacé, sombre, tendu : beaucoup de respiration (P7).

Ce que chaque version isole :
  A — naïf : 808 SANS glide (notes posées, pas de slide, pas de legato), hats
      réguliers à VÉLOCITÉ CONSTANTE sans rolls et SANS swing, kick aléatoire,
      mélodie en rng.choice pur. Le "avant" : robotique / mort / qui erre.
  B — principes : tout correct (glides, rolls, swing 16, motif vélocité, ancrage
      808 sur fondamentales, mélodie dirigée, respiration).
  C — poussé : glides exagérés, rolls plus fréquents/denses, hats plus denses,
      swing 16 un peu plus marqué. Pour juger si "plus" sert ou dessert.

Sorties :
  renders/05_drill_A_naif.wav  renders/05_drill_B_principes.wav
  renders/05_drill_C_pousse.wav  renders/05_drill_B.song.json
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))
import numpy as np
import theory
from song import Song, Track, Note, FX
from render import render_to_wav
import melody as mel
import drill

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)

TEMPO = 142          # BPM, ressenti en demi-temps (~71 "perçu")
BARS = 8
BPBAR = 4.0

# --- Harmonie : Do# mineur, sombre. Progression i - bVI - bII(phryg) - i.
#     On reste en degrés ; le 808 prend la FONDAMENTALE de chaque accord.
KEY_ROOT = 49                       # C#2-ish ref ; on calcule en relatif
SCALE_NAME = "phrygian"             # gamme sombre/menaçante
SCALE = theory.SCALES[SCALE_NAME]   # [0,1,3,5,7,8,10]
# Fondamentales (degrés de la gamme) par mesure, sur 8 mesures.
# i(0) - i(0) - bVI(5) - bVII(6) | bII(1) - i(0) - bVI(5) - V-ish(4)
BAR_ROOT_DEGREE = [0, 0, 5, 6, 1, 0, 5, 4]
ROOT_808_BASE = 25                  # MIDI très grave (sub) : ~C#1 / D1 zone

# Instruments partagés (même son entre A/B/C — seule la compo/timing change)
KIT = {"type": "drums", "click": 0.0}
B808 = {"type": "808", "decay": 1.1, "drive": 2.2, "click": 0.12,
        "tail": 0.25, "amp": 0.95}
BELL = {"type": "fm", "ratio": 3.01, "index": 4.0, "index_decay": 3.0,
        "a": 0.002, "d": 0.25, "s": 0.25, "r": 0.4, "amp": 0.42}

KICK_FX = [FX("eq", {"highpass": 30, "lowpass": 6000})]
B808_FX = [FX("saturate", {"drive": 1.4, "mix": 0.35}),
           FX("eq", {"highpass": 22, "lowpass": 220})]
HAT_FX = [FX("eq", {"highpass": 600})]
BELL_FX = [FX("delay", {"time_beats": 0.375, "feedback": 0.34, "mix": 0.26}),
           FX("reverb", {"decay": 2.0, "mix": 0.30, "damp": 4200})]

MASTER_FX = [FX("compressor", {"threshold_db": -16, "ratio": 3.0,
                               "attack": 0.005, "release": 0.12, "makeup_db": 2.0})]


def root_midi_for_bar(bar: int, base: int = ROOT_808_BASE) -> int:
    """MIDI de la fondamentale (sub) de la mesure, via le degré de la gamme."""
    deg = BAR_ROOT_DEGREE[bar % len(BAR_ROOT_DEGREE)]
    return mel.degree_to_midi(deg, base, SCALE)


# ===========================================================================
# A — NAÏF (ignore les principes)
# ===========================================================================
def build_A():
    rng = np.random.default_rng(11)
    kick = Track("kick", dict(KIT)); kick.fx = list(KICK_FX); kick.gain = 1.0
    hats = Track("hats", dict(KIT)); hats.fx = list(HAT_FX); hats.gain = 0.6
    snare = Track("snare", dict(KIT)); snare.gain = 0.9
    bass = Track("808", dict(B808)); bass.fx = list(B808_FX); bass.gain = 0.95
    bell = Track("bell", dict(BELL)); bell.fx = list(BELL_FX); bell.gain = 0.55

    for bar in range(BARS):
        b0 = bar * BPBAR
        # KICK aléatoire (pas de lien avec le 808)
        for step in range(16):
            if rng.random() < 0.18:
                kick.add(Note(36, b0 + step * 0.25, 0.5, 0.95))
        # SNARE sur 2 ET 4 (backbeat "classique", pas demi-temps) — pile grille
        for sp in (1.0, 3.0):
            snare.add(Note(38, b0 + sp, 0.3, 0.9))
        # HATS : 16 doubles-croches PILE sur la grille, VÉLOCITÉ CONSTANTE, no roll
        for step in range(16):
            hats.add(Note(42, b0 + step * 0.25, 0.10, 0.6))
        # 808 : une note par mesure, POSÉE (pas de glide, pas de chevauchement)
        rm = root_midi_for_bar(bar)
        b808 = dict(B808); b808["glide"] = 0.0   # AUCUN slide
        bass.instrument = b808
        bass.add(Note(rm, b0, 1.8, 0.95))
        # MÉLODIE : rng.choice pur dans la gamme, rythme aléatoire, pas de contour
        notes_pool = [mel.degree_to_midi(d, KEY_ROOT + 24, SCALE) for d in range(8)]
        for step in range(8):
            if rng.random() < 0.5:
                p = int(rng.choice(notes_pool))
                bell.add(Note(p, b0 + step * 0.5, 0.45, 0.6))

    return [kick, hats, snare, bass, bell]


# ===========================================================================
# Mélodie dirigée (B/C) : phrygienne, sombre, contour + motif + respiration
# ===========================================================================
def chord_degrees_at_bar(bar: int):
    """Degrés (dans la gamme) de la triade construite sur la fondamentale du bar."""
    root_deg = BAR_ROOT_DEGREE[bar % len(BAR_ROOT_DEGREE)]
    # triade par tierces diatoniques dans la gamme : root, +2 degrés, +4 degrés
    return [(root_deg + i) % len(SCALE) for i in (0, 2, 4)]


def build_melody(rng, dense=False) -> Track:
    bell = Track("bell", dict(BELL)); bell.fx = list(BELL_FX); bell.gain = 0.55
    mel_root = KEY_ROOT + 24            # registre aigu en contraste avec le 808
    # 4 phrases de 2 mesures. Contour macro = grande arche, climax phrase 3 (P2).
    # Drill = espacé : grille clairsemée, rest_prob élevé (P7).
    if dense:
        grid = [0.0, 0.5, 1.5, 2.0, 3.0, 3.5, 4.0, 5.0, 5.5, 6.0, 7.0]
        rest = 0.20
    else:
        grid = [0.0, 1.5, 2.0, 3.5, 4.0, 5.5, 6.0, 7.0]
        rest = 0.34
    contours = ["arch", "ascending", "arch", "descending"]
    ranges   = [5, 6, 8, 4]
    lows     = [0, 1, 2, 0]

    motif = None
    for ph in range(4):
        base = ph * 8
        cfg = mel.PhraseConfig(
            root_midi=mel_root, scale_intervals=SCALE,
            contour=contours[ph], range_degrees=ranges[ph],
            low_degree=lows[ph], step_ratio=0.82, rest_prob=rest)
        abs_fn = (lambda b, base=base: chord_degrees_at_bar(int((base + b) // BPBAR)))
        notes = mel.generate_phrase(grid, cfg, rng, chord_degrees_at=abs_fn)
        if ph == 0:
            motif = notes
        elif ph == 1 and motif:
            notes = mel.vary_motif(motif, rng, transpose=2, invert=False)
            notes = [(b, (mel.snap_to_scale(m, mel_root, SCALE) if m else None))
                     for b, m in notes]
        elif ph == 3 and motif:
            notes = [(b, m) for b, m in motif]   # reprise (clôture, P6)
        for k, (b, midi) in enumerate(notes):
            if midi is None:
                continue
            nxt = notes[k + 1][0] if k + 1 < len(notes) else grid[-1] + 1.0
            dur = min(1.4, max(0.3, (nxt - b) * 0.85))
            strong = abs(b - round(b)) < 1e-6
            vel = 0.62 if strong else 0.48
            bell.add(Note(int(midi), base + b, dur, vel))
    return bell


# ===========================================================================
# 808 glissé (B/C) : suit les fondamentales, GLISSE entre les notes (legato).
# ===========================================================================
def build_808_pair(rng, cfg, glide_amt=7, glide_time=0.07, overlap=0.12):
    """Deux pistes 808 : 'slide' (avec glide) et 'flat' (sans), pour différencier
    par note quel coup glisse. Notes legato (chevauchement)."""
    hits = []
    for bar in range(BARS):
        kbeats = drill.kick_beats(bar, cfg)
        rm = root_midi_for_bar(bar)
        prev_rm = root_midi_for_bar(bar - 1) if bar > 0 else rm
        for j, kb in enumerate(kbeats):
            new_root = (j == 0 and rm != prev_rm)
            slide = new_root or (rng.random() < 0.30)
            hits.append([kb, rm, slide])
    hits.sort(key=lambda h: h[0])

    slide_tr = Track("808", dict(B808, glide=glide_amt, glide_time=glide_time))
    slide_tr.fx = list(B808_FX); slide_tr.gain = 0.95
    flat_tr = Track("808_sub", dict(B808, glide=0.0))
    flat_tr.fx = list(B808_FX); flat_tr.gain = 0.95

    for i, (kb, rm, slide) in enumerate(hits):
        nxt = hits[i + 1][0] if i + 1 < len(hits) else BARS * BPBAR
        dur = (nxt - kb) + overlap
        (slide_tr if slide else flat_tr).add(Note(rm, kb, dur, 0.95))
    return [slide_tr, flat_tr]


# ===========================================================================
# B — PRINCIPES
# ===========================================================================
def build_B():
    rng = np.random.default_rng(7)
    cfg = drill.DrillConfig()   # swing16=0.54, rolls modérés, motif vélocité

    kick = Track("kick", dict(KIT)); kick.fx = list(KICK_FX); kick.gain = 1.0
    snare = Track("snare", dict(KIT)); snare.gain = 0.9
    hats = Track("hats", dict(KIT)); hats.fx = list(HAT_FX); hats.gain = 0.55

    for bar in range(BARS):
        variation = (bar % 4 == 3)      # P10 : variation toutes les 4 mesures
        ks = drill.kick_snare_bar(bar, rng, cfg, TEMPO, BPBAR, variation=variation)
        for n in ks:
            if n.pitch == drill.KICK:
                kick.add(n)
            else:
                snare.add(n)
        for n in drill.hats_bar(bar, rng, cfg, TEMPO, BPBAR):
            hats.add(n)

    bass_tracks = build_808_pair(np.random.default_rng(3), cfg,
                                 glide_amt=7, glide_time=0.07, overlap=0.12)
    bell = build_melody(np.random.default_rng(21), dense=False)

    return [kick, hats, snare] + bass_tracks + [bell]


# ===========================================================================
# C — POUSSÉ (glides exagérés, rolls denses, hats denses, swing un peu + marqué)
# ===========================================================================
def build_C():
    rng = np.random.default_rng(7)
    cfg = drill.DrillConfig(
        swing16=0.57,
        roll_steps=[3, 7, 10, 14],
        roll_prob=0.7,
        roll_subdiv=4,
        open_hat_prob=0.4,
    )
    kick = Track("kick", dict(KIT)); kick.fx = list(KICK_FX); kick.gain = 1.0
    snare = Track("snare", dict(KIT)); snare.gain = 0.9
    hats = Track("hats", dict(KIT)); hats.fx = list(HAT_FX); hats.gain = 0.55

    for bar in range(BARS):
        variation = (bar % 2 == 1)
        ks = drill.kick_snare_bar(bar, rng, cfg, TEMPO, BPBAR, variation=variation)
        for n in ks:
            (kick if n.pitch == drill.KICK else snare).add(n)
        for n in drill.hats_bar(bar, rng, cfg, TEMPO, BPBAR):
            hats.add(n)

    bass_tracks = build_808_pair(np.random.default_rng(3), cfg,
                                 glide_amt=12, glide_time=0.10, overlap=0.18)
    bell = build_melody(np.random.default_rng(21), dense=True)
    return [kick, hats, snare] + bass_tracks + [bell]


# ===========================================================================
def make_song(name, tracks):
    s = Song(tempo=TEMPO, key="C#", scale=SCALE_NAME, name=name)
    s.tracks = tracks
    s.master_fx = list(MASTER_FX)
    return s


if __name__ == "__main__":
    songs = {
        "A_naif": build_A(),
        "B_principes": build_B(),
        "C_pousse": build_C(),
    }
    for tag, tracks in songs.items():
        s = make_song(f"drill_{tag}", tracks)
        out = render_to_wav(s, R(f"05_drill_{tag}.wav"))
        if tag == "B_principes":
            s.save(R("05_drill_B.song.json"))
        # diag peak
        from render import render_song
        peak = float(np.max(np.abs(render_song(s))))
        print(f"  {out}  peak={peak:.3f}")
    print("  " + R("05_drill_B.song.json"))
