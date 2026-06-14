"""
fx.py — Chaîne d'effets appliquée aux pistes et au master.

Chaque effet : fonction (signal_mono_or_stereo, params, song_ctx) -> signal.
Tout en numpy/scipy. Les effets travaillent sur du mono OU du stéréo (n,2) ;
ceux qui sont intrinsèquement stéréo (delay ping-pong) renvoient du stéréo.

`song_ctx` fournit le tempo/SR pour les effets synchronisés au tempo (delay).
"""

from __future__ import annotations

import os
import sys
from typing import Any, Dict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import synth  # noqa: E402

SR = synth.SR


def _as_mono(sig):
    return sig.mean(axis=1) if sig.ndim == 2 else sig


def fx_eq(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """EQ simple : highpass + lowpass + low/high shelf grossiers."""
    sr = ctx["sr"]
    if p.get("highpass"):
        sig = synth.highpass(sig, p["highpass"], sr)
    if p.get("lowpass"):
        sig = synth.lowpass(sig, p["lowpass"], sr)
    # shelf basse : mélange d'une version passe-bas gagnée
    if p.get("lowshelf_db") and p.get("lowshelf_hz"):
        g = 10 ** (p["lowshelf_db"] / 20) - 1
        sig = sig + g * synth.lowpass(sig, p["lowshelf_hz"], sr)
    if p.get("highshelf_db") and p.get("highshelf_hz"):
        g = 10 ** (p["highshelf_db"] / 20) - 1
        sig = sig + g * synth.highpass(sig, p["highshelf_hz"], sr)
    return sig


def fx_reverb(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Réverbération par convolution avec une réponse exponentielle bruitée.

    Léger, mono->mono. params : decay (s), mix [0,1], pre_delay (s).
    """
    sr = ctx["sr"]
    decay = p.get("decay", 1.2)
    mix = p.get("mix", 0.25)
    pre = int(p.get("pre_delay", 0.02) * sr)
    n_ir = int(decay * sr)
    rng = np.random.default_rng(7)
    ir = rng.uniform(-1, 1, n_ir) * np.exp(-np.linspace(0, 6, n_ir))
    ir = synth.lowpass(ir, p.get("damp", 6000), sr)  # amortit l'aigu (naturel)
    ir /= np.max(np.abs(ir)) + 1e-9
    mono = _as_mono(sig)
    wet = np.convolve(mono, ir)[:len(mono) + pre]
    wet = np.concatenate([np.zeros(pre), wet])[:len(mono)]
    wet = wet / (np.max(np.abs(wet)) + 1e-9) * np.max(np.abs(mono) + 1e-9)
    out = (1 - mix) * mono + mix * wet
    return out


def fx_delay(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Delay synchronisé au tempo. params : time_beats, feedback, mix, pingpong.

    Si pingpong=True, renvoie un signal STÉRÉO dont les échos alternent
    gauche/droite (largeur + mouvement). Sinon, delay mono classique.
    """
    sr = ctx["sr"]; tempo = ctx["tempo"]
    t_s = p.get("time_beats", 0.5) * 60.0 / tempo
    d = max(1, int(t_s * sr))
    fb = p.get("feedback", 0.35)
    mix = p.get("mix", 0.25)
    mono = _as_mono(sig)
    n = len(mono)

    if not p.get("pingpong"):
        echo = np.zeros(n + d * 8)
        echo[:n] = mono
        for i in range(d, len(echo)):
            echo[i] += fb * echo[i - d]
        echo = echo[:n]
        return (1 - mix) * mono + mix * echo

    # ping-pong : chaque répétition est envoyée sur un canal alterné
    tail = d * 8
    left = np.zeros(n + tail)
    right = np.zeros(n + tail)
    left[:n] = mono  # le son sec part au centre (réparti ensuite)
    # construit les échos : tap k (k>=1) sur L si k impair, R si k pair
    cur = mono.copy()
    for k in range(1, 9):
        cur = np.concatenate([np.zeros(d), cur[:-d] if len(cur) > d else cur]) * fb
        seg = np.zeros(n + tail)
        m = min(len(cur), n + tail)
        seg[:m] = cur[:m]
        if k % 2 == 1:
            right[:len(seg)] += seg
        else:
            left[:len(seg)] += seg
    dry = np.zeros(n + tail); dry[:n] = mono
    l = (1 - mix) * dry + mix * (dry * 0.5 + left)
    r = (1 - mix) * dry + mix * (dry * 0.5 + right)
    return np.stack([l, r], axis=1)


def fx_compressor(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Compresseur peak feed-forward simple (mono ou stéréo, lien stéréo)."""
    sr = ctx["sr"]
    thr = 10 ** (p.get("threshold_db", -18) / 20)
    ratio = p.get("ratio", 3.0)
    atk = max(1, int(p.get("attack", 0.005) * sr))
    rel = max(1, int(p.get("release", 0.08) * sr))
    makeup = 10 ** (p.get("makeup_db", 0) / 20)
    mono = _as_mono(sig)
    env = np.zeros(len(mono)); e = 0.0
    a_c = np.exp(-1 / atk); r_c = np.exp(-1 / rel)
    absx = np.abs(mono)
    for i in range(len(mono)):
        coeff = a_c if absx[i] > e else r_c
        e = coeff * e + (1 - coeff) * absx[i]
        env[i] = e
    gain = np.ones(len(mono))
    over = env > thr
    gain[over] = (thr * (env[over] / thr) ** (1 / ratio)) / (env[over] + 1e-12)
    gain *= makeup
    if sig.ndim == 2:
        return sig * gain[:, None]
    return sig * gain


def fx_saturate(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Saturation douce (tanh) — chaleur, distorsion harmonique. params: drive, mix."""
    drive = p.get("drive", 2.0)
    mix = p.get("mix", 1.0)
    wet = np.tanh(sig * drive) / np.tanh(drive)
    return (1 - mix) * sig + mix * wet


def fx_bitcrush(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Réduction de bits + decimation (lo-fi). params: bits, downsample."""
    bits = p.get("bits", 10)
    ds = p.get("downsample", 1)
    levels = 2 ** bits
    out = np.round(sig * (levels / 2 - 1)) / (levels / 2 - 1)
    if ds > 1:
        out = np.repeat(out[::ds], ds)[:len(sig)]
    return out


def _lfo(n, rate_hz, sr, phase=0.0):
    """Oscillateur basse fréquence [-1,1] pour les FX de modulation."""
    t = np.arange(n) / sr
    return np.sin(2 * np.pi * rate_hz * t + phase)


def fx_chorus(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Chorus : copies légèrement désaccordées/retardées → épaisseur, largeur.

    params : rate (Hz, ~0.4-1.5), depth (ms, ~5-20), mix, voices (2-3), stereo.
    Sortie stéréo si stereo=True (voix panées L/R → largeur).
    """
    sr = ctx["sr"]
    rate = p.get("rate", 0.8); depth_ms = p.get("depth", 12.0)
    mix = p.get("mix", 0.4); voices = int(p.get("voices", 2))
    stereo = p.get("stereo", True)
    mono = _as_mono(sig); n = len(mono)
    base = int(0.018 * sr)               # delay de base ~18ms
    depth = depth_ms / 1000 * sr
    idx = np.arange(n)
    wet_l = np.zeros(n); wet_r = np.zeros(n)
    for v in range(voices):
        ph = 2 * np.pi * v / max(1, voices)
        mod = base + depth * (0.5 + 0.5 * _lfo(n, rate * (1 + 0.1 * v), sr, ph))
        read = np.clip(idx - mod, 0, n - 1)
        i0 = read.astype(int); frac = read - i0
        voice = mono[i0] * (1 - frac) + mono[np.clip(i0 + 1, 0, n - 1)] * frac
        if stereo and v % 2 == 1:
            wet_r += voice
        else:
            wet_l += voice
    norm = max(1, voices)
    wet_l /= norm; wet_r /= (norm if stereo else norm)
    if stereo:
        l = (1 - mix) * mono + mix * (wet_l + 0.3 * wet_r)
        r = (1 - mix) * mono + mix * (wet_r + 0.3 * wet_l)
        return np.stack([l, r], axis=1)
    return (1 - mix) * mono + mix * wet_l


def fx_phaser(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Phaser : chaîne d'all-pass modulés → balayage de creux (notches). Mouvement.

    params : rate (Hz ~0.3-1), depth (0-1), stages (4-8), feedback, mix.
    """
    sr = ctx["sr"]
    rate = p.get("rate", 0.5); depth = p.get("depth", 0.7)
    stages = int(p.get("stages", 6)); fb = p.get("feedback", 0.3)
    mix = p.get("mix", 0.5)
    mono = _as_mono(sig); n = len(mono)
    lfo = 0.5 + 0.5 * _lfo(n, rate, sr)         # 0..1
    # fréquence des all-pass balayée entre 200 et 1600 Hz
    fmin, fmax = 200, 1600
    out = np.zeros(n)
    # all-pass variable, traité par blocs (coeff constant par bloc) pour la vitesse
    block = 256
    state = np.zeros(stages)
    last = 0.0                                    # dernier échantillon de sortie (scalaire)
    for i in range(0, n, block):
        seg = mono[i:i + block].copy()
        f = fmin + (fmax - fmin) * (depth * lfo[i] + (1 - depth) * 0.5)
        tn = np.tan(np.pi * f / sr)
        a = (tn - 1) / (tn + 1)
        x = seg + fb * last                      # feedback du bloc précédent
        for s in range(stages):
            y = np.empty_like(x)
            st = state[s]
            for k in range(len(x)):              # all-pass récursif (échantillon par échantillon)
                yk = a * x[k] + st
                st = x[k] - a * yk
                y[k] = yk
            state[s] = st
            x = y
        out[i:i + block] = x
        last = float(x[-1]) if len(x) else last
    return (1 - mix) * mono + mix * out


def fx_flanger(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Flanger : delay très court modulé + feedback → effet 'jet'. params: rate, depth, feedback, mix."""
    sr = ctx["sr"]
    rate = p.get("rate", 0.3); depth_ms = p.get("depth", 3.0)
    fb = p.get("feedback", 0.5); mix = p.get("mix", 0.5)
    mono = _as_mono(sig); n = len(mono)
    base = int(0.001 * sr); depth = depth_ms / 1000 * sr
    mod = base + depth * (0.5 + 0.5 * _lfo(n, rate, sr))
    out = np.zeros(n)
    for i in range(n):
        d = int(mod[i])
        out[i] = mono[i] + fb * (out[i - d] if i - d >= 0 else 0.0)
    return (1 - mix) * mono + mix * out


def fx_tremolo(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Tremolo : modulation d'amplitude. params: rate (Hz), depth (0-1)."""
    sr = ctx["sr"]
    rate = p.get("rate", 5.0); depth = p.get("depth", 0.5)
    n = sig.shape[0]
    mod = 1 - depth * (0.5 + 0.5 * _lfo(n, rate, sr))
    return sig * (mod[:, None] if sig.ndim == 2 else mod)


def fx_autopan(sig, p: Dict[str, Any], ctx) -> np.ndarray:
    """Auto-pan : déplace le son gauche-droite. params: rate (Hz), depth (0-1). -> stéréo."""
    sr = ctx["sr"]
    rate = p.get("rate", 0.5); depth = p.get("depth", 0.8)
    mono = _as_mono(sig); n = len(mono)
    pos = depth * _lfo(n, rate, sr)              # -depth..+depth
    angle = (pos + 1) * np.pi / 4
    return np.stack([mono * np.cos(angle), mono * np.sin(angle)], axis=1)


FX_REGISTRY = {
    "eq": fx_eq, "reverb": fx_reverb, "delay": fx_delay,
    "compressor": fx_compressor, "saturate": fx_saturate, "bitcrush": fx_bitcrush,
    "chorus": fx_chorus, "phaser": fx_phaser, "flanger": fx_flanger,
    "tremolo": fx_tremolo, "autopan": fx_autopan,
}


def apply_chain(sig, chain, ctx) -> np.ndarray:
    """Applique une liste de FX (objets avec .type/.params) en série."""
    for f in chain:
        fn = FX_REGISTRY.get(f.type)
        if fn:
            sig = fn(sig, f.params, ctx)
    return sig
