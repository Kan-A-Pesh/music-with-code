"""
render.py — Rendu déterministe d'un Song en audio (WAV).

Pipeline :
    pour chaque piste non-mutée (ou solo) :
        pour chaque événement :
            Note  -> instruments.render_note() placé à sa position
            Clip  -> sample chargé/transposé/gagné, placé à sa position
        somme -> chaîne FX de piste -> gain/pan -> bus stéréo
    somme des bus -> master FX -> normalisation douce -> WAV

Déterministe : mêmes entrées => même sortie (les instruments à bruit utilisent
des seeds fixes). Aucun état caché.
"""

from __future__ import annotations

import os
import sys
from typing import Optional

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
import instruments as inst  # noqa: E402
import fx as fxmod  # noqa: E402
import mastering  # noqa: E402
from song import Song, Track, Note, Clip  # noqa: E402

SR = synth.SR


def _add_at(buf: np.ndarray, sig: np.ndarray, start_sample: int):
    """Additionne `sig` dans `buf` à partir de start_sample (clippe la fin)."""
    end = min(len(buf), start_sample + len(sig))
    if end > start_sample:
        buf[start_sample:end] += sig[:end - start_sample]


def render_track(track: Track, song: Song, n_samples: int,
                 sr: int = SR) -> np.ndarray:
    """Rend une piste en mono (avant pan/gain), FX de piste appliqués."""
    buf = np.zeros(n_samples + sr)  # marge pour les queues
    proj_dir = getattr(song, "_dir", ".")

    for ev in track.events:
        start_sample = int(round(song.beats_to_sec(ev.start) * sr))
        if isinstance(ev, Note):
            dur_s = song.beats_to_sec(ev.dur)
            sig = inst.render_note(track.instrument, ev.pitch, dur_s, ev.vel, sr)
            _add_at(buf, sig, start_sample)
        elif isinstance(ev, Clip):
            path = ev.sample if os.path.isabs(ev.sample) else os.path.join(proj_dir, ev.sample)
            data = inst.load_sample(path, sr)
            if ev.offset or ev.length:
                o = int(ev.offset * sr)
                l = int(ev.length * sr) if ev.length else len(data) - o
                data = data[o:o + l]
            if ev.pitch_shift:
                data = inst.render_sample(data, ev.pitch_shift, sr)
            _add_at(buf, data * ev.gain, start_sample)

    ctx = {"sr": sr, "tempo": song.tempo}
    buf = fxmod.apply_chain(buf, track.fx, ctx)

    # --- automation (courbes de paramètres dans le temps) ---
    for autom in getattr(track, "automation", []):
        buf = _apply_automation(buf, autom, song, sr)

    return buf * track.gain


def _automation_curve(autom, n: int, song: Song, sr: int) -> np.ndarray:
    """Échantillonne une courbe d'automation (points [beat,val]) sur n échantillons."""
    pts = sorted(autom.points, key=lambda p: p[0])
    if not pts:
        return None
    xs = np.array([song.beats_to_sec(b) * sr for b, _ in pts])
    ys = np.array([v for _, v in pts], dtype=float)
    idx = np.arange(n)
    return np.interp(idx, xs, ys, left=ys[0], right=ys[-1])


def _apply_automation(buf: np.ndarray, autom, song: Song, sr: int) -> np.ndarray:
    """Applique une courbe d'automation au buffer. Targets : gain, cutoff."""
    target = autom.target.split(".")[-1]  # "instrument.cutoff" -> "cutoff"
    curve = _automation_curve(autom, len(buf), song, sr)
    if curve is None:
        return buf
    if target in ("gain", "volume", "amp"):
        return buf * curve
    if target in ("cutoff", "filter", "lpf"):
        # filtre passe-bas variable, appliqué par blocs (état continu via lfilter)
        from scipy.signal import lfilter, butter
        block = 2048
        out = np.zeros_like(buf)
        zi = None
        for i in range(0, len(buf), block):
            seg = buf[i:i + block]
            fc = float(np.clip(np.mean(curve[i:i + len(seg)]), 80, sr / 2 - 200))
            b, a = butter(2, fc / (sr / 2), btype="low")
            if zi is None:
                zi = np.zeros(max(len(a), len(b)) - 1)
            seg_out, zi = lfilter(b, a, seg, zi=zi)
            out[i:i + len(seg)] = seg_out
        return out
    return buf


def render_song(song: Song, sr: int = SR, tail: float = 1.5) -> np.ndarray:
    """Rend le morceau complet en stéréo (n,2), normalisé doucement."""
    total_beats = song.total_beats()
    n_samples = int(song.beats_to_sec(total_beats) * sr) + int(tail * sr)

    soloed = [t for t in song.tracks if t.solo]
    active = soloed if soloed else [t for t in song.tracks if not t.mute]

    # mastering auto activé par défaut (désactivable via song.automaster=False)
    automaster = getattr(song, "automaster", True)

    mix = np.zeros((n_samples + sr, 2))
    for track in active:
        out = render_track(track, song, n_samples, sr)
        # rééquilibrage des gains par rôle (basses contenues, mélodique en avant)
        if automaster:
            out = out * mastering.role_gain_for(track.name)
        if out.ndim == 2:          # un FX stéréo (ex delay ping-pong) a élargi la piste
            st = out
        else:
            st = synth.pan(out, track.pan)   # -> (len, 2)
        end = min(len(mix), len(st))
        mix[:end] += st[:end]

    ctx = {"sr": sr, "tempo": song.tempo}
    if song.master_fx:
        # master FX en stéréo : on traite chaque canal mono via la chaîne,
        # sauf compresseur qui gère déjà le stéréo.
        mix = _apply_master(mix, song.master_fx, ctx)

    if automaster:
        # master bus auto : EQ correctif vers la cible du genre + anti-criard + limiteur
        genre = _detect_genre(song)
        mix = mastering.auto_master(mix, sr, genre=genre, strength=0.7)
    else:
        peak = np.max(np.abs(mix))
        if peak > 0:
            mix = mix / peak * 0.89
    return mix


def _detect_genre(song) -> str:
    """Devine le genre pour choisir la courbe cible de mastering."""
    txt = (song.name + " " + getattr(song, "scale", "")).lower()
    for g in ("lofi", "house", "drill", "ambient"):
        if g in txt:
            return g
    if "lo-fi" in txt or "chill" in txt:
        return "lofi"
    return "default"


def _apply_master(mix, chain, ctx):
    for f in chain:
        fn = fxmod.FX_REGISTRY.get(f.type)
        if not fn:
            continue
        if f.type == "compressor":
            mix = fn(mix, f.params, ctx)
        else:
            l = fn(mix[:, 0], f.params, ctx)
            r = fn(mix[:, 1], f.params, ctx)
            n = min(len(l), len(r))
            mix = np.stack([l[:n], r[:n]], axis=1)
    return mix


def render_to_wav(song: Song, path: str, sr: int = SR) -> str:
    """Rend et écrit le WAV. Retourne le chemin."""
    audio = render_song(song, sr)
    synth.write_wav(path, audio, sr, autonorm=False)
    return path


if __name__ == "__main__":
    # auto-test minimal : une gamme montante en synth
    s = Song(tempo=120, name="selftest")
    t = s.add_track(Track("lead", {"type": "synth", "wave": "saw", "cutoff": 3000}))
    for i, p in enumerate([60, 62, 64, 65, 67, 69, 71, 72]):
        t.add(Note(p, start=i * 0.5, dur=0.45, vel=0.8))
    out = render_to_wav(s, "renders/_selftest.wav")
    import numpy as _np
    a = render_song(s)
    print("OK", out, "shape", a.shape, "peak", round(float(_np.max(_np.abs(a))), 3))
