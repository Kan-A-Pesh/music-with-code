"""
instruments.py — Banque d'instruments pour le renderer.

Un "instrument" transforme une Note (pitch/dur/vel en secondes) en buffer audio
mono numpy. Chaque instrument est décrit dans le Song par un dict
`{"type": "...", ...params}` — donc entièrement éditable / sérialisable.

Tous les instruments sont du **code pur** (numpy + lib/synth.py), aucun sample
externe requis (le sampler, lui, lit des .wav fournis par l'utilisateur).

Pour ajouter un instrument : écrire une fonction render_xxx(freq, dur_s, vel,
params, sr) -> np.ndarray mono, et l'enregistrer dans INSTRUMENTS.
"""

from __future__ import annotations

import os
import sys
from typing import Any, Callable, Dict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import synth  # noqa: E402

SR = synth.SR


# ---------------------------------------------------------------------------
# Instruments mélodiques / harmoniques
# ---------------------------------------------------------------------------

def render_synth(freq: float, dur_s: float, vel: float,
                 params: Dict[str, Any], sr: int = SR) -> np.ndarray:
    """Synthé soustractif générique : oscillateur band-limited + ADSR + filtre.

    params: wave (sine|saw|square|triangle), a,d,s,r (ADSR en s),
            cutoff (Hz, None=pas de filtre), q (résonance), detune (cents),
            voices (unison), amp.
    """
    wave = params.get("wave", "saw")
    a = params.get("a", 0.01); d = params.get("d", 0.12)
    s = params.get("s", 0.7);  r = params.get("r", 0.2)
    cutoff = params.get("cutoff")
    q = params.get("q", 0.7)
    amp = params.get("amp", 0.7)
    voices = params.get("voices", 1)
    detune = params.get("detune", 0.0)   # cents d'écart max entre voix

    osc_dur = dur_s + r
    osc_fns = {"sine": lambda f, du: synth.sine(f, du, sr),
               "triangle": lambda f, du: synth.triangle(f, du, sr),
               "square": lambda f, du: synth.square_bl(f, du, sr),
               "saw": lambda f, du: synth.saw_bl(f, du, sr)}
    osc_fn = osc_fns.get(wave, osc_fns["saw"])

    if voices > 1 and detune:
        raw = None
        for i in range(voices):
            # répartit les voix symétriquement autour de la fréquence centrale
            c = (i / (voices - 1) - 0.5) * 2 if voices > 1 else 0
            f_i = freq * 2 ** (c * detune / 1200.0)
            v = osc_fn(f_i, osc_dur)
            raw = v if raw is None else raw[:len(v)] + v[:len(raw)]
        raw = raw / voices
    else:
        raw = osc_fn(freq, osc_dur)

    env = synth.adsr(dur_s, a, d, s, r, sr)
    n = min(len(raw), len(env))
    out = raw[:n] * env[:n]

    if cutoff:
        if q and q > 0.71:
            out = synth.resonant_lowpass(out, cutoff, q, sr)
        else:
            out = synth.lowpass(out, cutoff, sr)
    return synth.fade(out * amp * vel, 0.003, 0.003, sr)


def render_pluck(freq: float, dur_s: float, vel: float,
                 params: Dict[str, Any], sr: int = SR) -> np.ndarray:
    """Corde pincée par Karplus-Strong (bruit filtré en boucle). Son naturel."""
    amp = params.get("amp", 0.8)
    decay = params.get("decay", 0.996)   # facteur de décroissance de la boucle
    N = max(2, int(round(sr / freq)))
    total = int((dur_s + 0.3) * sr)
    buf = np.random.default_rng(int(freq) % 9999).uniform(-1, 1, N)
    out = np.zeros(total)
    idx = 0
    for i in range(total):
        out[i] = buf[idx]
        nxt = (idx + 1) % N
        buf[idx] = decay * 0.5 * (buf[idx] + buf[nxt])
        idx = nxt
    return synth.fade(out * amp * vel, 0.001, 0.02, sr)


def render_808(freq: float, dur_s: float, vel: float,
               params: Dict[str, Any], sr: int = SR) -> np.ndarray:
    """Basse 808 : sinus sub avec pitch-glide d'attaque + drive, longue traîne.

    params : glide (demi-tons de glissando descendant au départ),
             glide_time (s), decay (forme de l'extinction), drive (saturation),
             click (transitoire d'attaque), amp.
    Le glide montant->cible imite le portamento des 808 trap/drill.
    """
    glide = params.get("glide", 0.0)        # demi-tons AU-DESSUS de la cible au départ
    glide_time = params.get("glide_time", 0.06)
    decay = params.get("decay", 1.4)
    drive = params.get("drive", 1.5)
    click = params.get("click", 0.15)
    amp = params.get("amp", 0.9)
    total = dur_s + params.get("tail", 0.3)
    t = synth.t_axis(total, sr)
    # fréquence : part de freq*2^(glide/12) et glisse vers freq
    if glide:
        g = np.exp(-t / max(1e-4, glide_time))
        f_inst = freq * 2 ** (glide / 12.0 * g)
    else:
        f_inst = np.full_like(t, freq)
    phase = 2 * np.pi * np.cumsum(f_inst) / sr
    body = np.sin(phase)
    # enveloppe : attaque quasi-instantanée, longue décroissance exponentielle
    env = np.exp(-decay * np.linspace(0, 1, len(t)) * (1.0 / max(0.2, dur_s)))
    env = np.exp(-decay * t / max(0.2, total))
    out = np.tanh(body * drive) / np.tanh(drive)
    out = out * env
    if click:
        nc = int(0.004 * sr)
        out[:nc] += click * np.random.default_rng(5).uniform(-1, 1, nc)
    return synth.fade(out * amp * vel, 0.0008, 0.02, sr)


def render_fm(freq: float, dur_s: float, vel: float,
              params: Dict[str, Any], sr: int = SR) -> np.ndarray:
    """Synthèse FM simple : 1 porteuse + 1 modulatrice. Cloches, e-pianos, basses."""
    ratio = params.get("ratio", 2.0)     # f_mod / f_carrier
    index = params.get("index", 3.0)     # profondeur de modulation
    a = params.get("a", 0.005); d = params.get("d", 0.3)
    s = params.get("s", 0.4); r = params.get("r", 0.3)
    amp = params.get("amp", 0.7)
    t = synth.t_axis(dur_s + r, sr)
    mod = np.sin(2 * np.pi * freq * ratio * t) * index
    # l'index décroît souvent dans le temps (cloche) :
    idx_env = np.exp(-params.get("index_decay", 2.0) * np.linspace(0, 1, len(t)))
    carrier = np.sin(2 * np.pi * freq * t + mod * idx_env)
    env = synth.adsr(dur_s, a, d, s, r, sr)
    n = min(len(carrier), len(env))
    return synth.fade(carrier[:n] * env[:n] * amp * vel, 0.003, 0.005, sr)


# ---------------------------------------------------------------------------
# Percussions — la hauteur MIDI sert d'identifiant de pièce de batterie
# ---------------------------------------------------------------------------

def _kick(dur_s, vel, params, sr):
    f0 = params.get("f0", 120.0); f1 = params.get("f1", 45.0)
    pitch_t = params.get("pitch_decay", 0.03)
    amp_decay = params.get("amp_decay", 6.0)
    click = params.get("click", 0.0)
    t = synth.t_axis(max(dur_s, 0.4), sr)
    fenv = f1 + (f0 - f1) * np.exp(-t / pitch_t)
    phase = 2 * np.pi * np.cumsum(fenv) / sr
    body = np.sin(phase) * np.exp(-amp_decay * t)
    if click:
        body[:int(0.002*sr)] += click * np.random.default_rng(1).uniform(-1,1, int(0.002*sr))
    return synth.fade(body * vel, 0.0005, 0.01, sr)


def _snare(dur_s, vel, params, sr):
    tone_f = params.get("tone", 190.0)
    tone_decay = params.get("tone_decay", 12.0)
    noise_decay = params.get("noise_decay", 18.0)
    mix = params.get("noise_mix", 0.7)
    t = synth.t_axis(max(dur_s, 0.3), sr)
    tone = np.sin(2*np.pi*tone_f*t) * np.exp(-tone_decay*t) * (1-mix)
    nz = np.random.default_rng(2).uniform(-1,1,len(t)) * np.exp(-noise_decay*t) * mix
    nz = synth.highpass(nz, 1200, sr)
    return synth.fade((tone+nz) * vel, 0.0005, 0.01, sr)


def _hat(dur_s, vel, params, sr):
    decay = params.get("decay", 40.0)
    hp = params.get("hp", 7000)
    t = synth.t_axis(max(dur_s, 0.15), sr)
    nz = np.random.default_rng(3).uniform(-1,1,len(t)) * np.exp(-decay*t)
    return synth.fade(synth.highpass(nz, hp, sr) * vel, 0.0003, 0.005, sr)


def _clap(dur_s, vel, params, sr):
    t = synth.t_axis(max(dur_s, 0.3), sr)
    nz = np.random.default_rng(4).uniform(-1,1,len(t))
    env = np.exp(-22*t)
    out = synth.bandpass(nz, 900, 3000, sr) * env
    return synth.fade(out * vel, 0.0005, 0.01, sr)


_DRUM_PIECES: Dict[int, Callable] = {
    36: _kick,   # C1  kick
    38: _snare,  # D1  snare
    39: _clap,   # D#1 clap
    42: _hat,    # F#1 closed hat
    46: _hat,    # A#1 open hat (decay plus long via params)
}


# nom de sous-dict accepté par pièce (pour params imbriqués {"kick": {...}})
_PIECE_KEY = {36: "kick", 38: "snare", 39: "clap", 42: "hat", 46: "hat"}


def render_drums(freq: float, dur_s: float, vel: float,
                 params: Dict[str, Any], sr: int = SR, pitch: int = 36) -> np.ndarray:
    """Kit de batterie. La hauteur MIDI sélectionne la pièce (GM-like).

    Accepte les params à plat ({"f0":..,"decay":..}) OU imbriqués par pièce
    ({"kick":{"f0":..}, "snare":{...}}). Les params imbriqués de la pièce
    courante sont fusionnés par-dessus les params plats.
    """
    piece = _DRUM_PIECES.get(pitch, _kick)
    # ne garde que les params plats (on retire les sous-dicts de pièces)
    p = {k: v for k, v in params.items()
         if k not in ("kick", "snare", "clap", "hat", "openhat", "open_hat")}
    # fusionne le sous-dict spécifique à cette pièce s'il existe
    key = _PIECE_KEY.get(pitch)
    if key and isinstance(params.get(key), dict):
        p.update(params[key])
    # open hat (46) : alias et decay plus long par défaut
    if pitch == 46:
        if isinstance(params.get("openhat"), dict):
            p.update(params["openhat"])
        if isinstance(params.get("open_hat"), dict):
            p.update(params["open_hat"])
        p.setdefault("decay", 8.0)
    return piece(dur_s, vel, p, sr)


# ---------------------------------------------------------------------------
# Sampler — lecture d'un .wav avec transposition (resample naïf)
# ---------------------------------------------------------------------------

_SAMPLE_CACHE: Dict[str, np.ndarray] = {}


def load_sample(path: str, sr: int = SR) -> np.ndarray:
    """Charge un WAV mono float [-1,1], resamplé à sr si besoin. Caché.

    Gère 16/24/32-bit PCM et float (le module `wave` ne lit pas le 24-bit
    correctement, donc on décode la profondeur réelle à la main).
    """
    if path in _SAMPLE_CACHE:
        return _SAMPLE_CACHE[path]
    import wave
    with wave.open(path, "rb") as w:
        n_ch = w.getnchannels(); fr = w.getframerate()
        sampwidth = w.getsampwidth()           # octets par échantillon
        raw = w.readframes(w.getnframes())

    if sampwidth == 2:                          # 16-bit
        data = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif sampwidth == 3:                        # 24-bit : 3 octets -> int32
        a = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        val = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
        val = np.where(val & 0x800000, val - 0x1000000, val)  # signe
        data = val.astype(np.float64) / 8388608.0
    elif sampwidth == 4:                        # 32-bit int
        data = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    elif sampwidth == 1:                        # 8-bit non signé
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128) / 128.0
    else:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0

    if n_ch == 2:
        data = data.reshape(-1, 2).mean(axis=1)
    if fr != sr:
        n_new = int(len(data) * sr / fr)
        data = np.interp(np.linspace(0, len(data), n_new, endpoint=False),
                         np.arange(len(data)), data)
    _SAMPLE_CACHE[path] = data
    return data


def render_sample(data: np.ndarray, pitch_shift: float = 0.0,
                  sr: int = SR) -> np.ndarray:
    """Transpose un buffer par resample (change aussi la durée, comme un vinyle)."""
    if pitch_shift == 0:
        return data
    ratio = 2 ** (pitch_shift / 12.0)
    n_new = int(len(data) / ratio)
    return np.interp(np.linspace(0, len(data), n_new, endpoint=False),
                     np.arange(len(data)), data)


# ---------------------------------------------------------------------------
# Multisample : un instrument à partir de samples réels (CC0), transposés
# ---------------------------------------------------------------------------

_SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "..", "samples")


def _note_name_to_midi(name: str) -> int:
    """'c4'->60, 'a2'->45, 'g#3'->56. Sert à parser les noms de fichiers samples."""
    name = name.strip().lower()
    base = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
    i = 0
    pc = base[name[0]]; i = 1
    if i < len(name) and name[i] in "#b":
        pc += 1 if name[i] == "#" else -1; i += 1
    octave = int(name[i:])
    return pc + 12 * (octave + 1)


def render_multisample(pitch: int, dur_s: float, vel: float,
                       params: Dict[str, Any], sr: int = SR) -> np.ndarray:
    """Joue une note depuis une banque de samples (multi-échantillonné).

    params : zones = liste de [chemin_relatif, midi_de_reference] (ou un dossier
    via 'folder' + 'prefix' auto-détectés). Choisit le sample le plus proche,
    transpose du delta, applique une enveloppe de volume (release/tenue).
    """
    zones = params.get("zones")
    if not zones:
        return synth.silence(dur_s, sr)
    # choisit la zone (sample) dont la note de réf est la plus proche
    best = min(zones, key=lambda z: abs(z[1] - pitch))
    rel_path, ref_midi = best[0], best[1]
    path = rel_path if os.path.isabs(rel_path) else os.path.join(_SAMPLES_DIR, rel_path)
    try:
        data = load_sample(path, sr)
    except Exception:
        return synth.silence(dur_s, sr)
    semis = pitch - ref_midi
    # ANTI "bruit de paquebot" : transposer un sample de plus de ~max_semis le
    # dénature (un cello descendu de 2 octaves devient une corne de brume). On
    # replie alors par octaves pour rester dans une plage de transposition saine
    # — le sample garde son timbre, quitte à sonner une octave plus haut/bas.
    max_semis = params.get("max_transpose", 14)
    while semis > max_semis:
        semis -= 12
    while semis < -max_semis:
        semis += 12
    if semis != 0:
        data = render_sample(data, semis, sr)
    data = data * vel * params.get("amp", 1.0)

    # enveloppe : si le sample est plus long que la note, on coupe avec release ;
    # sinon on laisse sonner (les one-shots percussifs/pincés s'éteignent seuls).
    rel = params.get("release", 0.15)
    sustain = params.get("sustain", True)
    note_len = int((dur_s + rel) * sr)
    if sustain and len(data) > note_len:
        out = data[:note_len].copy()
        nr = int(rel * sr)
        if nr > 0 and len(out) > nr:
            out[-nr:] *= np.linspace(1, 0, nr)
        return synth.fade(out, 0.004, 0.004, sr)
    return synth.fade(data, 0.004, 0.01, sr)


def render_drumkit_samples(pitch: int, dur_s: float, vel: float,
                           params: Dict[str, Any], sr: int = SR) -> np.ndarray:
    """Batterie à partir de samples : la hauteur MIDI -> fichier via 'map'."""
    mapping = params.get("map", {})
    rel = mapping.get(str(pitch)) or mapping.get(pitch)
    if not rel:
        return synth.silence(dur_s, sr)
    path = rel if os.path.isabs(rel) else os.path.join(_SAMPLES_DIR, rel)
    try:
        data = load_sample(path, sr)
    except Exception:
        return synth.silence(dur_s, sr)
    return synth.fade(data * vel * params.get("amp", 1.0), 0.001, 0.006, sr)


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

INSTRUMENTS: Dict[str, Callable] = {
    "synth": render_synth,
    "pluck": render_pluck,
    "fm": render_fm,
    "808": render_808,
    "drums": render_drums,
}


def render_note(instrument: Dict[str, Any], pitch: int, dur_s: float,
                vel: float, sr: int = SR) -> np.ndarray:
    """Rend une note via l'instrument décrit par le dict `instrument`."""
    itype = instrument.get("type", "synth")
    params = {k: v for k, v in instrument.items() if k != "type"}
    freq = synth.midi_to_hz(pitch)
    if itype == "drums":
        return render_drums(freq, dur_s, vel, params, sr, pitch=pitch)
    if itype == "multisample":
        return render_multisample(pitch, dur_s, vel, params, sr)
    if itype == "drumkit_samples":
        return render_drumkit_samples(pitch, dur_s, vel, params, sr)
    fn = INSTRUMENTS.get(itype, render_synth)
    return fn(freq, dur_s, vel, params, sr)
