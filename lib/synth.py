"""
synth.py — Moteur audio partagé pour la librairie "music-by-code".

Tout est synthétisé en numpy pur (échantillon par échantillon ou vectorisé),
exporté en WAV 16/24-bit, et embarquable dans un notebook Jupyter via `play()`.

Conventions
-----------
- Fréquence d'échantillonnage par défaut : SR = 44100 Hz.
- Les signaux sont des `np.ndarray` float64 dans [-1, 1] (mono) ou de forme
  (n, 2) (stéréo).
- Le temps est toujours en secondes, les fréquences en Hz.

Ce module ne dépend que de numpy (+ scipy pour les filtres, optionnel) et de
IPython pour l'affichage en notebook.
"""

from __future__ import annotations

import hashlib
import os
import struct
import wave
from typing import Iterable, Sequence

import numpy as np

SR = 44100  # Hz, fréquence d'échantillonnage standard CD

# ---------------------------------------------------------------------------
# Conversions de hauteur (pitch)
# ---------------------------------------------------------------------------

A4_MIDI = 69
A4_HZ = 440.0


def midi_to_hz(midi: float, a4: float = A4_HZ) -> float:
    """Convertit un numéro de note MIDI en fréquence (Hz). 12-TET, A4=440."""
    return a4 * 2.0 ** ((midi - A4_MIDI) / 12.0)


def hz_to_midi(hz: float, a4: float = A4_HZ) -> float:
    """Inverse de midi_to_hz."""
    return A4_MIDI + 12.0 * np.log2(hz / a4)


_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_NAME_TO_PC = {n: i for i, n in enumerate(_NOTE_NAMES)}
_NAME_TO_PC.update({"Db": 1, "Eb": 3, "Gb": 6, "Ab": 8, "Bb": 10})


def note_to_midi(name: str) -> int:
    """'A4' -> 69, 'C4' -> 60, 'F#3' -> 54. Octave MIDI standard (C4=60)."""
    name = name.strip()
    # sépare lettre(+accidentel) et octave (peut être négative)
    i = 0
    while i < len(name) and (name[i].isalpha() or name[i] in "#b"):
        i += 1
    pc_name, octave = name[:i], int(name[i:])
    pc = _NAME_TO_PC[pc_name]
    return pc + 12 * (octave + 1)


def note_to_hz(name: str) -> float:
    return midi_to_hz(note_to_midi(name))


# ---------------------------------------------------------------------------
# Génération de temps / oscillateurs
# ---------------------------------------------------------------------------

def t_axis(dur: float, sr: int = SR) -> np.ndarray:
    """Axe temporel de `dur` secondes (n = round(dur*sr) échantillons)."""
    n = int(round(dur * sr))
    return np.arange(n) / sr


def _phase(freq, dur: float, sr: int = SR) -> np.ndarray:
    """Phase cumulée 2*pi*∫f dt. `freq` scalaire ou tableau (modulable)."""
    n = int(round(dur * sr))
    if np.isscalar(freq):
        return 2 * np.pi * freq * (np.arange(n) / sr)
    freq = np.asarray(freq, dtype=float)
    if len(freq) != n:
        freq = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(freq)), freq)
    return 2 * np.pi * np.cumsum(freq) / sr


def sine(freq, dur: float, sr: int = SR, phase: float = 0.0) -> np.ndarray:
    return np.sin(_phase(freq, dur, sr) + phase)


def saw(freq, dur: float, sr: int = SR) -> np.ndarray:
    """Dent de scie naïve [-1,1] (riche en harmoniques, peut aliaser haut)."""
    ph = _phase(freq, dur, sr)
    return 2.0 * (ph / (2 * np.pi) - np.floor(0.5 + ph / (2 * np.pi)))


def square(freq, dur: float, sr: int = SR, duty: float = 0.5) -> np.ndarray:
    ph = (_phase(freq, dur, sr) / (2 * np.pi)) % 1.0
    return np.where(ph < duty, 1.0, -1.0)


def triangle(freq, dur: float, sr: int = SR) -> np.ndarray:
    ph = (_phase(freq, dur, sr) / (2 * np.pi)) % 1.0
    return 2.0 * np.abs(2.0 * (ph - 0.5)) - 1.0


def noise(dur: float, sr: int = SR, seed: int | None = None) -> np.ndarray:
    """Bruit blanc uniforme [-1,1]."""
    rng = np.random.default_rng(seed)
    n = int(round(dur * sr))
    return rng.uniform(-1.0, 1.0, n)


# Oscillateurs band-limited (additive) — sans aliasing, pour démos propres.

def saw_bl(freq: float, dur: float, sr: int = SR, n_harm: int | None = None) -> np.ndarray:
    """Dent de scie band-limited : somme des harmoniques sous Nyquist."""
    t = t_axis(dur, sr)
    nyq = sr / 2
    kmax = n_harm or int(nyq // freq)
    out = np.zeros_like(t)
    for k in range(1, kmax + 1):
        out += ((-1) ** (k + 1)) * np.sin(2 * np.pi * k * freq * t) / k
    return (2 / np.pi) * out


def square_bl(freq: float, dur: float, sr: int = SR, n_harm: int | None = None) -> np.ndarray:
    """Carré band-limited : harmoniques impaires seulement."""
    t = t_axis(dur, sr)
    nyq = sr / 2
    kmax = n_harm or int(nyq // freq)
    out = np.zeros_like(t)
    for k in range(1, kmax + 1, 2):
        out += np.sin(2 * np.pi * k * freq * t) / k
    return (4 / np.pi) * out


# ---------------------------------------------------------------------------
# Enveloppes
# ---------------------------------------------------------------------------

def adsr(dur: float, a: float = 0.01, d: float = 0.1, s: float = 0.7,
         r: float = 0.2, sr: int = SR) -> np.ndarray:
    """Enveloppe ADSR. `dur` = durée note tenue (sustain inclus) AVANT release.

    Longueur totale = dur + r. a/d/r en secondes, s niveau [0,1].
    """
    n_a = int(a * sr)
    n_d = int(d * sr)
    n_r = int(r * sr)
    n_s = max(0, int(dur * sr) - n_a - n_d)
    env = np.concatenate([
        np.linspace(0, 1, n_a, endpoint=False) if n_a else np.array([]),
        np.linspace(1, s, n_d, endpoint=False) if n_d else np.array([]),
        np.full(n_s, s),
        np.linspace(s, 0, n_r) if n_r else np.array([]),
    ])
    return env


def perc_env(dur: float, attack: float = 0.002, sr: int = SR,
             curve: float = 4.0) -> np.ndarray:
    """Enveloppe percussive : attaque rapide + décroissance exponentielle."""
    n = int(round(dur * sr))
    na = max(1, int(attack * sr))
    env = np.ones(n)
    env[:na] = np.linspace(0, 1, na)
    tail = np.exp(-curve * np.linspace(0, 1, n - na))
    env[na:] = tail
    return env


def fade(sig: np.ndarray, fin: float = 0.005, fout: float = 0.005,
         sr: int = SR) -> np.ndarray:
    """Applique un court fade in/out pour éviter les clics."""
    out = sig.copy()
    ni, no = int(fin * sr), int(fout * sr)
    if ni:
        ramp = np.linspace(0, 1, ni)
        out[:ni] *= ramp[:, None] if out.ndim == 2 else ramp
    if no:
        ramp = np.linspace(1, 0, no)
        out[-no:] *= ramp[:, None] if out.ndim == 2 else ramp
    return out


# ---------------------------------------------------------------------------
# Filtres (scipy si dispo, sinon fallback simple)
# ---------------------------------------------------------------------------

def _biquad(sig, cutoff, sr, btype, q=0.707):
    from scipy.signal import butter, sosfilt, iirfilter
    if btype in ("low", "high"):
        sos = butter(2, cutoff / (sr / 2), btype=btype, output="sos")
    else:  # band
        low, high = cutoff
        sos = butter(2, [low / (sr / 2), high / (sr / 2)], btype="band", output="sos")
    return sosfilt(sos, sig)


def lowpass(sig, cutoff: float, sr: int = SR):
    return _biquad(sig, cutoff, sr, "low")


def highpass(sig, cutoff: float, sr: int = SR):
    return _biquad(sig, cutoff, sr, "high")


def bandpass(sig, low: float, high: float, sr: int = SR):
    return _biquad(sig, (low, high), sr, "band")


def resonant_lowpass(sig, cutoff: float, q: float = 5.0, sr: int = SR):
    """Passe-bas résonant (biquad RBJ)."""
    from scipy.signal import lfilter
    w0 = 2 * np.pi * cutoff / sr
    alpha = np.sin(w0) / (2 * q)
    cosw = np.cos(w0)
    b0 = (1 - cosw) / 2
    b1 = 1 - cosw
    b2 = (1 - cosw) / 2
    a0 = 1 + alpha
    a1 = -2 * cosw
    a2 = 1 - alpha
    b = np.array([b0, b1, b2]) / a0
    a = np.array([1.0, a1 / a0, a2 / a0])
    return lfilter(b, a, sig)


# ---------------------------------------------------------------------------
# Mixage / utilitaires
# ---------------------------------------------------------------------------

def normalize(sig: np.ndarray, peak: float = 0.95) -> np.ndarray:
    m = np.max(np.abs(sig))
    return sig * (peak / m) if m > 0 else sig


def mix(*sigs: np.ndarray) -> np.ndarray:
    """Additionne des signaux de longueurs différentes (zero-pad au plus long)."""
    n = max(len(s) for s in sigs)
    out = np.zeros(n if sigs[0].ndim == 1 else (n, 2))
    for s in sigs:
        out[:len(s)] += s
    return out


def place(sig: np.ndarray, at: float, total: float, sr: int = SR) -> np.ndarray:
    """Place `sig` à l'instant `at` (s) dans un buffer de durée `total` (s)."""
    n = int(round(total * sr))
    out = np.zeros(n if sig.ndim == 1 else (n, 2))
    start = int(round(at * sr))
    end = min(n, start + len(sig))
    out[start:end] += sig[:end - start]
    return out


def stereo(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    n = max(len(left), len(right))
    out = np.zeros((n, 2))
    out[:len(left), 0] = left
    out[:len(right), 1] = right
    return out


def pan(sig: np.ndarray, position: float = 0.0) -> np.ndarray:
    """Panning équal-power. position -1=gauche, 0=centre, +1=droite."""
    angle = (position + 1) * np.pi / 4  # 0..pi/2
    l = sig * np.cos(angle)
    r = sig * np.sin(angle)
    return stereo(l, r)


def silence(dur: float, sr: int = SR) -> np.ndarray:
    return np.zeros(int(round(dur * sr)))


# ---------------------------------------------------------------------------
# Note utilitaire : un "instrument" simple par défaut
# ---------------------------------------------------------------------------

def tone(freq: float, dur: float, wave: str = "sine", sr: int = SR,
         a=0.01, d=0.1, s=0.7, r=0.2, amp=0.5) -> np.ndarray:
    """Une note : oscillateur + ADSR. `wave` in {sine,saw,square,triangle}."""
    osc = {"sine": sine, "saw": saw, "square": square, "triangle": triangle}[wave]
    raw = osc(freq, dur, sr)
    env = adsr(dur, a, d, s, r, sr)
    n = min(len(raw), len(env))
    # prolonge l'oscillateur sur la phase de release
    full = osc(freq, dur + r, sr)
    n = min(len(full), len(env))
    return amp * full[:n] * env[:n]


# ---------------------------------------------------------------------------
# Export WAV + lecture notebook
# ---------------------------------------------------------------------------

def to_int16(sig: np.ndarray) -> np.ndarray:
    sig = np.clip(sig, -1.0, 1.0)
    return (sig * 32767).astype("<i2")


def write_wav(path: str, sig: np.ndarray, sr: int = SR,
              autonorm: bool = True) -> str:
    """Écrit un WAV 16-bit (mono ou stéréo). Crée les dossiers parents."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = normalize(sig, 0.95) if autonorm else sig
    data16 = to_int16(data)
    n_ch = 1 if data16.ndim == 1 else data16.shape[1]
    with wave.open(path, "wb") as w:
        w.setnchannels(n_ch)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data16.tobytes())
    return path


def play(sig: np.ndarray, sr: int = SR, autonorm: bool = True):
    """Retourne un IPython.display.Audio pour écoute inline en notebook."""
    from IPython.display import Audio
    data = normalize(sig, 0.95) if autonorm else sig
    if data.ndim == 2:  # Audio attend (n_channels, n_samples)
        data = data.T
    return Audio(data, rate=sr, normalize=False)


def save_and_play(path: str, sig: np.ndarray, sr: int = SR, autonorm: bool = True):
    """Écrit le WAV sur disque ET retourne un widget Audio. Best of both."""
    write_wav(path, sig, sr, autonorm)
    return play(sig, sr, autonorm)
