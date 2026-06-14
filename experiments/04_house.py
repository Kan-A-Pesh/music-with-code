"""
Exp04 — House / four-on-the-floor : A/B/C de validation des 10 principes.

But (cf. experiments/_BRIEF_genres.md) : démontrer à l'oreille l'apport (ou non)
des principes sur un genre RADICALEMENT différent du lo-fi. La house est le
contre-exemple parfait pour P9 (swing) : elle est DROITE. swing=0.5 n'est pas un
oubli, c'est le bon choix. Et P2 (contour / build d'énergie) y est CENTRAL.

Trois versions, MÊME morceau (~8 mesures, 125 BPM, Do mineur), seule la méthode
de composition/arrangement change :

  A_naif    : tout présent dès la 1re mesure, aucune évolution, vélocités plates,
              basse/accords en rng.choice, pas de pump, pas de build. Le "avant".
  B_principes : four-on-the-floor propre, open-hat sur les contretemps ("tss"),
              basse offbeat pompée, stabs d'accords offbeat sur progression
              mineure (theory.progression), lead dirigé (knowledge/melody.py avec
              contour), SIDECHAIN PUMP sur basse+accords, et BUILD D'ÉNERGIE :
              les éléments entrent progressivement (drums -> +basse -> +accords ->
              +lead) et un sweep de cutoff montant ouvre les accords vers le climax.
              swing=0.5 (DROIT, volontaire — test clé de P9). Le "après".
  C_pousse  : comme B mais paramètres forcés — pump plus profond, build plus
              marqué, et un TRÈS léger swing (0.52) pour entendre si ça dégrade le
              feel droit de la house.

Particularité technique : le moteur normalise toute la somme au rendu et n'applique
PAS les courbes d'Automation. Pour obtenir le pump, le build (gating par section)
et le sweep de cutoff, on rend des STEMS par piste (render.render_track), on leur
applique nos enveloppes en numpy, puis on somme -> master FX -> normalisation ->
WAV. La version B est aussi sauvegardée en .song.json (preuve d'éditabilité) avec
le squelette de pistes (sans nos post-traitements de pump/build, qui sont la
démonstration "code" du build d'énergie).

Sorties :
  renders/04_house_A_naif.wav
  renders/04_house_B_principes.wav
  renders/04_house_C_pousse.wav
  renders/04_house_B.song.json
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))

import numpy as np
import synth
import theory
import melody as mel
from song import Song, Track, Note, FX
from render import render_track
import fx as fxmod

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)
SR = synth.SR

# --- réglages communs A/B/C (tempo/longueur identiques) ---
TEMPO = 125
BARS = 8
BPBAR = 4.0
TOTAL_BEATS = BARS * BPBAR

# Drum kit MIDI
KICK, SNARE, CLAP, HAT, OPEN_HAT = 36, 38, 39, 42, 46

# Tonalité : Do mineur (aeolian). Progression mineure i-VI-III-VII (très house).
KEY_ROOT = 60                              # C4 référence
SCALE = theory.SCALES["natural_minor"]     # [0,2,3,5,7,8,10]
# progression sur 8 mesures : i VI III VII | i VI III VII (deux fois 4 mesures)
ROMANS = ["i", "vi", "iii", "vii"]
PROG = theory.progression(KEY_ROOT, ROMANS, key="natural_minor", sevenths=False)
# fondamentales (pour la basse), en degrés de gamme 0-based : i=0, VI=5, III=2, VII=6
PROG_ROOT_DEG = [0, 5, 2, 6]

# ----------------------------------------------------------------------------
# Instruments (mêmes timbres A/B/C — seule la composition change)
# ----------------------------------------------------------------------------
DRUM_INSTR = {"type": "drums"}
BASS_INSTR = {"type": "synth", "wave": "saw", "cutoff": 700, "q": 0.7,
              "a": 0.002, "d": 0.10, "s": 0.0, "r": 0.05, "amp": 0.85}
CHORD_INSTR = {"type": "synth", "wave": "saw", "cutoff": 1700, "q": 1.4,
               "a": 0.002, "d": 0.18, "s": 0.0, "r": 0.10, "amp": 0.45, "voices": 3,
               "detune": 14}
LEAD_INSTR = {"type": "synth", "wave": "square", "cutoff": 2600, "q": 0.7,
              "a": 0.005, "d": 0.15, "s": 0.4, "r": 0.18, "amp": 0.42}

CHORD_FX = [FX("reverb", {"decay": 1.2, "mix": 0.18, "damp": 6000})]
LEAD_FX = [FX("delay", {"time_beats": 0.75, "feedback": 0.3, "mix": 0.22}),
           FX("reverb", {"decay": 1.4, "mix": 0.18, "damp": 6000})]

MASTER_FX = [
    FX("compressor", {"threshold_db": -14, "ratio": 2.2, "attack": 0.008,
                      "release": 0.10, "makeup_db": 2}),
    FX("eq", {"highpass": 30, "lowpass": 17000}),
]


def midi_of(deg, octave=0):
    """Degré de gamme (Do min) -> MIDI, octave en octaves."""
    return mel.degree_to_midi(deg + 7 * octave, KEY_ROOT, SCALE)


# ============================================================================
# DRUMS
# ============================================================================
def build_drums_B(swing=0.5, humanize_ms=0.0, rng=None, variation=True) -> Track:
    """Four-on-the-floor house : kick chaque temps, clap 2&4, open-hat sur les
    contretemps ('et' de chaque temps = le 'tss'), closed hats en croches.

    swing : 0.5 = DROIT (house). >0.5 décale la croche faible (test C).
    humanize_ms : micro-jitter TRÈS faible (house assume la rigueur machine).
    """
    if rng is None:
        rng = np.random.default_rng(0)
    t = Track("drums", dict(DRUM_INSTR))
    jitter_b = humanize_ms / 1000.0 * TEMPO / 60.0

    def jit(x):
        if jitter_b <= 0:
            return x
        return max(0.0, x + rng.triangular(-jitter_b, 0.0, jitter_b))

    for bar in range(BARS):
        b0 = bar * BPBAR
        # KICK : pile sur chaque temps (la house ne swingue PAS le kick)
        for beat in range(4):
            t.add(Note(KICK, b0 + beat, 0.30, 0.98))
        # CLAP/SNARE backbeat 2 & 4
        for beat in (1, 3):
            t.add(Note(CLAP, jit(b0 + beat), 0.20, 0.80))
        # OPEN HAT sur les contretemps ('et' = +0.5 de chaque temps) : le 'tss'
        offb = 0.5 if swing == 0.5 else swing  # position de la croche faible
        for beat in range(4):
            t.add(Note(OPEN_HAT, jit(b0 + beat + offb), 0.22, 0.55))
        # CLOSED HATS en croches (motif d'accents métrique — P8 léger)
        hat_motif = [0.0, 0.45, 0.0, 0.40, 0.0, 0.42, 0.0, 0.38]  # creux sur les 'et'
        for e in range(8):
            pos = b0 + e * 0.5 if (swing == 0.5 or e % 2 == 0) else b0 + (e // 2) + swing
            v = hat_motif[e]
            if v <= 0:
                continue  # 'et' laissé à l'open hat
            t.add(Note(HAT, jit(pos), 0.10, v))
        # P10 anti-boucle : très léger fill toutes les 4 mesures (ghost clap + open
        # hat supplémentaire), seulement si variation activée
        if variation and bar % 4 == 3:
            t.add(Note(CLAP, jit(b0 + 3.5), 0.18, 0.45))
            t.add(Note(OPEN_HAT, jit(b0 + 3.75), 0.25, 0.5))
    t.gain = 0.92
    return t


def build_drums_A(rng) -> Track:
    """Naïf : éléments présents mais sans intention. On garde un four-on-the-floor
    (sinon ce n'est plus de la house) MAIS vélocités plates et placement des hats
    en rng.choice (pas de motif d'accents, pas de contretemps clair, pas de fill)."""
    t = Track("drums", dict(DRUM_INSTR))
    for bar in range(BARS):
        b0 = bar * BPBAR
        for beat in range(4):
            t.add(Note(KICK, b0 + beat, 0.30, 0.9))      # vélocité plate
        for beat in (1, 3):
            t.add(Note(CLAP, b0 + beat, 0.20, 0.7))
        # hats : double-croches pleines, vélocité constante, aucun accent ni 'tss'
        for s in range(16):
            t.add(Note(HAT, b0 + s * 0.25, 0.10, 0.5))
        # open hats jetés au hasard, sans logique de contretemps
        for _ in range(2):
            pos = float(rng.choice([0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0]))
            t.add(Note(OPEN_HAT, b0 + pos, 0.22, 0.5))
    t.gain = 0.92
    return t


# ============================================================================
# BASS — note courte offbeat qui rebondit, registre grave
# ============================================================================
def build_bass_B(rng) -> Track:
    """Basse house : une note par temps qui 'pompe' en OFFBEAT (sur les 'et',
    entre les kicks). Fondamentale de l'accord (ancrage P5), petits mouvements
    (P3) avec broderie d'octave occasionnelle (P10)."""
    t = Track("bass", dict(BASS_INSTR))
    for bar in range(BARS):
        b0 = bar * BPBAR
        root_deg = PROG_ROOT_DEG[bar % 4]
        for beat in range(4):
            # note sur le 'et' du temps (offbeat) -> pompe entre les kicks
            pos = b0 + beat + 0.5
            deg = root_deg
            # P3/P10 : de temps en temps la quinte ou l'octave (mouvement conjoint
            # à l'échelle de l'accord), mais la fondamentale domine
            r = rng.random()
            if r < 0.18:
                deg = root_deg + 4      # quinte (5e degré au-dessus de la fonda)
            elif r < 0.26:
                deg = root_deg + 7      # octave
            t.add(Note(midi_of(deg, octave=-2), pos, 0.32, 0.9))
    t.gain = 0.9
    return t


def build_bass_A(rng) -> Track:
    """Naïf : notes de basse en rng.choice pur sur la grille, pile sur les temps
    (pas d'offbeat, pas de pompe), aucun ancrage harmonique, hauteurs erratiques."""
    t = Track("bass", dict(BASS_INSTR))
    pool = [midi_of(d, octave=-2) for d in range(7)]
    for bar in range(BARS):
        b0 = bar * BPBAR
        for beat in range(4):
            p = int(rng.choice(pool))     # hauteur indépendante du contexte
            t.add(Note(p, b0 + beat, 0.32, 0.85))  # pile sur le temps, plat
    t.gain = 0.9
    return t


# ============================================================================
# CHORDS — stabs courts en offbeat, progression mineure (P5/P6)
# ============================================================================
def build_chords_B(rng) -> Track:
    """Stabs d'accords courts en OFFBEAT (sur les 'et' de 2 et 4 typiquement),
    progression mineure i-VI-III-VII. Voicing resserré, léger 'strum' (P8)."""
    t = Track("chords", dict(CHORD_INSTR)); t.fx = list(CHORD_FX)
    for bar in range(BARS):
        b0 = bar * BPBAR
        chord_notes = PROG[bar % 4]
        # voicing : on monte tout dans un registre médium et on resserre
        voiced = [n + 12 for n in chord_notes]
        # stabs offbeat : 'et' de chaque temps (pousse le groove), pas sur le temps 1
        stab_positions = [0.5, 1.5, 2.5, 3.5]
        for sp in stab_positions:
            # micro-strum : les notes de l'accord ne tombent pas exactement ensemble
            for k, n in enumerate(voiced):
                strum = k * 0.012
                t.add(Note(n, b0 + sp + strum, 0.22, 0.7))
    t.gain = 0.85
    return t


def build_chords_A(rng) -> Track:
    """Naïf : un accord plaqué pile sur le temps 1 de chaque mesure, tenu, même
    voicing partout, aucune syncope, choisi au hasard (pas de progression)."""
    t = Track("chords", dict(CHORD_INSTR)); t.fx = list(CHORD_FX)
    for bar in range(BARS):
        b0 = bar * BPBAR
        # accord aléatoire (ignore la progression / l'ancrage)
        deg = int(rng.choice([0, 1, 2, 3, 4, 5, 6]))
        notes = [midi_of(deg, 1), midi_of(deg + 2, 1), midi_of(deg + 4, 1)]
        for n in notes:
            t.add(Note(n, b0 + 0.0, 3.8, 0.55))   # plaqué, tenu, plat
    t.gain = 0.85
    return t


# ============================================================================
# LEAD — ligne synth dirigée (knowledge/melody.py, contour) ; P2/P3/P5/P6/P7
# ============================================================================
def chord_degrees_at(beat):
    """Degrés (dans Do min) de l'accord courant au beat donné — pour l'ancrage."""
    bar = int(beat // BPBAR) % 4
    degs = []
    for m in PROG[bar % 4]:
        rel = (m - KEY_ROOT) % 12
        if rel in SCALE:
            degs.append(SCALE.index(rel))
    return degs


def build_lead_B(rng) -> Track:
    """Lead house simple et dirigé : contour en arche sur les 8 mesures (climax aux
    ~2/3), mouvement conjoint, ancrage sur les accords, motif répété/varié, et de
    la respiration (silences). Entre seulement à la 2e moitié (build P2)."""
    t = Track("lead", dict(LEAD_INSTR)); t.fx = list(LEAD_FX)
    root = KEY_ROOT + 12            # registre lead autour de C5
    # 4 phrases de 2 mesures. Grille rythmique simple, plutôt droite.
    phrase_grid = [0.0, 1.0, 1.5, 2.0, 3.0, 3.5, 4.0, 5.0, 6.0, 7.0]
    contours = ["ascending", "arch", "arch", "descending"]
    ranges = [5, 6, 8, 5]
    lows = [0, 0, 1, 0]
    motif = None
    for ph in range(4):
        base = ph * 8
        cfg = mel.PhraseConfig(root_midi=root, scale_intervals=SCALE,
                               contour=contours[ph], range_degrees=ranges[ph],
                               low_degree=lows[ph], step_ratio=0.82, rest_prob=0.22)
        abs_fn = (lambda b, base=base: chord_degrees_at(base + b))
        notes = mel.generate_phrase(phrase_grid, cfg, rng, chord_degrees_at=abs_fn)
        if ph == 0:
            motif = notes
        elif ph == 1 and motif:
            notes = mel.vary_motif(motif, rng, transpose=2)
            notes = [(b, (mel.snap_to_scale(m, root, SCALE) if m else None))
                     for b, m in notes]
        elif ph == 3 and motif:
            notes = list(motif)     # reprise -> clôture (P6)
        for k, (b, midi) in enumerate(notes):
            if midi is None:
                continue
            nxt = notes[k + 1][0] if k + 1 < len(notes) else phrase_grid[-1] + 1.0
            dur = min(0.9, max(0.22, (nxt - b) * 0.85))
            strong = abs(b - round(b)) < 1e-6
            vel = 0.7 if strong else 0.55
            t.add(Note(int(midi), base + b, dur, vel))
    t.gain = 0.7
    return t


# ============================================================================
# Construction des Songs (squelette éditable)
# ============================================================================
def make_song_A(name):
    rng = np.random.default_rng(11)
    s = Song(tempo=TEMPO, key="C", scale="natural_minor", name=name)
    s.tracks = [build_drums_A(rng), build_bass_A(rng),
                build_chords_A(rng), build_lead_B(np.random.default_rng(99))]
    s.master_fx = list(MASTER_FX)
    return s


def make_song_B(name, swing=0.5, humanize_ms=2.0):
    s = Song(tempo=TEMPO, key="C", scale="natural_minor", name=name)
    s.tracks = [
        build_drums_B(swing=swing, humanize_ms=humanize_ms,
                      rng=np.random.default_rng(1)),
        build_bass_B(np.random.default_rng(2)),
        build_chords_B(np.random.default_rng(3)),
        build_lead_B(np.random.default_rng(4)),
    ]
    s.master_fx = list(MASTER_FX)
    return s


# ============================================================================
# Post-traitements : SIDECHAIN PUMP, BUILD (gating), SWEEP de cutoff
# (le moteur ne fait ni l'un ni l'autre nativement -> on opère sur les stems)
# ============================================================================
def pump_envelope(n_samples, depth=0.6, shape=1.6):
    """Enveloppe de 'ducking' à 1/temps : chaque kick écrase le volume puis il
    remonte. depth = profondeur du duck (0=rien, 1=coupe tout). Reproduit le
    sidechain house. Période = 1 beat (kick four-on-the-floor)."""
    beat_samples = int(round(60.0 / TEMPO * SR))
    env = np.ones(n_samples)
    # forme d'un cycle : creux au début (sur le kick), remontée exponentielle
    x = np.linspace(0, 1, beat_samples, endpoint=False)
    cycle = 1.0 - depth * (1.0 - x) ** shape   # =1-depth au kick -> 1.0 en fin de temps
    n_cycles = n_samples // beat_samples + 1
    full = np.tile(cycle, n_cycles)[:n_samples]
    env[:len(full)] = full
    return env


def section_gate(stem, enter_bar, fade_bars=1.0):
    """Build P2 : une piste n'entre qu'à partir de `enter_bar`, avec un court
    fondu d'entrée (fade_bars mesures). Avant : silence."""
    out = np.array(stem, copy=True)
    bar_samples = int(round(BPBAR * 60.0 / TEMPO * SR))
    enter = int(enter_bar * bar_samples)
    fade = max(1, int(fade_bars * bar_samples))
    if enter > 0:
        out[:min(enter, len(out))] = 0.0
    e0 = enter
    e1 = min(enter + fade, len(out))
    if e1 > e0:
        out[e0:e1] *= np.linspace(0.0, 1.0, e1 - e0)
    return out


def rising_cutoff(stem, lo_hz=500, hi_hz=4500, climax_frac=0.72):
    """Sweep P2 : filtre passe-bas dont la coupure MONTE jusqu'au climax (~2/3)
    puis se stabilise. Appliqué par blocs (approx d'une automation continue)."""
    n = len(stem)
    out = np.zeros(n)
    n_blocks = 64
    blk = n // n_blocks + 1
    for i in range(n_blocks):
        a = i * blk
        b = min(n, a + blk)
        if a >= n:
            break
        frac = (i + 0.5) / n_blocks
        if frac <= climax_frac:
            cut = lo_hz + (hi_hz - lo_hz) * (frac / climax_frac)
        else:
            cut = hi_hz
        # petit recouvrement de contexte pour limiter les clics de bloc
        ctx_a = max(0, a - 256)
        seg = synth.lowpass(stem[ctx_a:b], cut, SR)
        out[a:b] = seg[a - ctx_a: a - ctx_a + (b - a)]
    return out


def render_stem(track, song, n_samples):
    """Rend une piste seule en mono (FX de piste appliqués), longueur n_samples."""
    buf = render_track(track, song, n_samples, SR)
    return buf


def mixdown(stems_lr, master_fx):
    """Somme une liste de stems stéréo (n,2), applique le master, normalise."""
    n = max(s.shape[0] for s in stems_lr)
    mix = np.zeros((n, 2))
    for s in stems_lr:
        mix[:s.shape[0]] += s
    ctx = {"sr": SR, "tempo": TEMPO}
    for f in master_fx:
        fn = fxmod.FX_REGISTRY.get(f.type)
        if not fn:
            continue
        if f.type == "compressor":
            mix = fn(mix, f.params, ctx)
        else:
            l = fn(mix[:, 0], f.params, ctx)
            r = fn(mix[:, 1], f.params, ctx)
            m = min(len(l), len(r))
            mix = np.stack([l[:m], r[:m]], axis=1)
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = mix / peak * 0.89
    return mix


def to_stereo(mono, pan_pos):
    return synth.pan(mono, pan_pos)


def render_house(song, variant, swing=0.5):
    """Rend un Song house en appliquant pump/build/sweep selon la variante.

    variant 'A' : flat, aucun post-traitement (tout dès le début, pas de pump).
    variant 'B'/'C' : pump sur bass+chords, build (gating progressif), sweep cutoff.
    'C' force les paramètres (pump plus profond, build plus marqué).
    """
    n_samples = int(TOTAL_BEATS * 60.0 / TEMPO * SR) + int(1.5 * SR)
    by = {t.name: t for t in song.tracks}

    drums = render_stem(by["drums"], song, n_samples)
    bass = render_stem(by["bass"], song, n_samples)
    chords = render_stem(by["chords"], song, n_samples)
    lead = render_stem(by["lead"], song, n_samples)

    if variant == "A":
        stems = [to_stereo(drums, 0.0), to_stereo(bass, 0.0),
                 to_stereo(chords, -0.15), to_stereo(lead, 0.15)]
        return mixdown(stems, song.master_fx)

    # paramètres B vs C — entrées étalées pour faire MONTER l'énergie sur les 8
    # mesures, climax vers les 2/3 (bars 5-6), cf. P2 "climax unique aux ~2/3".
    if variant == "C":
        pump_depth = 0.80
        drums_in, bass_in, chords_in, lead_in = 0.0, 2.0, 4.0, 6.0
        sweep_lo, sweep_hi = 300, 5400
    else:  # B
        pump_depth = 0.55
        drums_in, bass_in, chords_in, lead_in = 0.0, 1.0, 3.0, 5.0
        sweep_lo, sweep_hi = 450, 4800

    pump = pump_envelope(len(bass), depth=pump_depth)

    # SIDECHAIN PUMP sur basse + accords (pas sur le kick : il déclenche le pump)
    bass = bass * pump[:len(bass)]
    chords = chords * pump[:len(chords)]

    # SWEEP de cutoff montant sur les accords (le build 'qui s'ouvre')
    chords = rising_cutoff(chords, lo_hz=sweep_lo, hi_hz=sweep_hi)

    # BUILD : entrée progressive des éléments
    drums = section_gate(drums, drums_in)
    bass = section_gate(bass, bass_in)
    chords = section_gate(chords, chords_in)
    lead = section_gate(lead, lead_in)

    stems = [to_stereo(drums, 0.0), to_stereo(bass, 0.0),
             to_stereo(chords, -0.18), to_stereo(lead, 0.18)]
    return mixdown(stems, song.master_fx)


def write(path, audio):
    synth.write_wav(path, audio, SR, autonorm=False)
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    rms = float(np.sqrt(np.mean(audio ** 2))) if audio.size else 0.0
    print(f"  {os.path.basename(path):28s} peak={peak:.3f} rms={rms:.3f} "
          f"samples={audio.shape[0]}")
    return peak


if __name__ == "__main__":
    print("House A/B/C — rendu :")

    song_A = make_song_A("house_A")
    song_B = make_song_B("house_B", swing=0.5, humanize_ms=2.0)   # DROIT (P9)
    song_C = make_song_B("house_C", swing=0.52, humanize_ms=3.0)  # léger swing test

    audio_A = render_house(song_A, "A")
    audio_B = render_house(song_B, "B", swing=0.5)
    audio_C = render_house(song_C, "C", swing=0.52)

    pA = write(R("04_house_A_naif.wav"), audio_A)
    pB = write(R("04_house_B_principes.wav"), audio_B)
    pC = write(R("04_house_C_pousse.wav"), audio_C)

    # JSON éditable de la version B (squelette de pistes)
    json_path = song_B.save(R("04_house_B.song.json"))
    print("  JSON :", os.path.basename(json_path))

    ok = all(0.0 < p < 0.999 for p in (pA, pB, pC))
    print("OK : 3 WAV + JSON sains." if ok
          else "ERREUR : un rendu est vide ou clippé !")
