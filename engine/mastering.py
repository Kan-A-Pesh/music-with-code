"""
mastering.py — Mastering automatique (filet de sécurité règle-based).

Constat (analyse des rendus agent) : gros déséquilibre fréquentiel — ex drill à
93% d'énergie dans les basses, médiums/aigus écrasés ; aigus isolés qui percent
et sonnent criards. Ce module corrige AUTOMATIQUEMENT vers une balance saine,
quoi que produise l'agent. Il n'empêche pas de bien mixer, il évite juste le son
objectivement moche.

Chaîne :
  1. Analyse de la balance spectrale par bandes.
  2. EQ correctif multi-bandes (matching doux vers une courbe cible par genre).
  3. High-pass de nettoyage (sub-rumble) + de-harsh léger (calme 6-9k si excessif).
  4. Compresseur de glue + limiteur soft (tanh) pour le niveau.
  5. Normalisation avec headroom.

100% numpy/scipy. Tout est borné/doux : on corrige, on ne détruit pas.
"""

from __future__ import annotations

import os
import sys
from typing import Dict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import synth  # noqa: E402

SR = synth.SR

# Bandes d'analyse (Hz)
BANDS = [
    ("sub", 20, 60), ("bass", 60, 250), ("lowmid", 250, 500),
    ("mid", 500, 2000), ("umid", 2000, 6000), ("pres", 6000, 10000),
    ("air", 10000, 20000),
]

# Courbes cibles APPROX (proportion d'énergie idéale par bande, somme ~1).
# Inspirées de masters équilibrés ; servent de référence au matching doux.
TARGETS: Dict[str, Dict[str, float]] = {
    "default":  {"sub": .10, "bass": .26, "lowmid": .16, "mid": .26, "umid": .12, "pres": .06, "air": .04},
    "lofi":     {"sub": .08, "bass": .26, "lowmid": .18, "mid": .28, "umid": .12, "pres": .05, "air": .03},
    "house":    {"sub": .12, "bass": .24, "lowmid": .14, "mid": .26, "umid": .14, "pres": .06, "air": .04},
    "drill":    {"sub": .16, "bass": .26, "lowmid": .12, "mid": .24, "umid": .12, "pres": .06, "air": .04},
    "ambient":  {"sub": .06, "bass": .20, "lowmid": .18, "mid": .28, "umid": .14, "pres": .08, "air": .06},
}


# Gains relatifs conseillés par rôle de piste (multiplie track.gain au rendu).
# Les basses doivent être contenues, le mélodique/harmonique en avant.
ROLE_GAIN = {
    # basses contenues
    "808": 0.72, "sub": 0.72, "bass": 0.78, "basse": 0.78,
    # batterie
    "kick": 0.88, "drum": 0.78, "perc": 0.7, "hat": 0.6, "hihat": 0.6,
    "snare": 0.82, "clap": 0.8,
    # sons BRILLANTS/AIGUS : l'oreille les perçoit BEAUCOUP plus forts qu'ils ne
    # sont (sensibilité 2-5kHz) → on les ATTÉNUE fort pour qu'ils ne dominent
    # pas le mix (surtout les mélodies denses de cloches/glock par-dessus un 808).
    "bell": 0.45, "glock": 0.42, "glass": 0.42, "vibra": 0.55, "chime": 0.42,
    "music_box": 0.42, "tubular": 0.45, "celest": 0.45,
    # mélodique / harmonique : présent mais pas écrasant
    "lead": 0.9, "melod": 0.9, "pad": 0.85, "chord": 0.92,
    "key": 0.92, "piano": 0.95, "rhodes": 0.95, "pluck": 0.88,
    "string": 0.9, "violin": 0.85, "cello": 0.95, "viola": 0.88,
    "guitar": 0.92, "organ": 0.85, "sax": 0.85, "arp": 0.85,
    "drone": 0.85, "vox": 1.0, "voice": 1.0,
}


def role_gain_for(track_name: str) -> float:
    """Gain conseillé pour une piste selon son nom/rôle (1.0 si inconnu)."""
    n = track_name.lower()
    for key, g in ROLE_GAIN.items():
        if key in n:
            return g
    return 1.0


def _band_energy(mono: np.ndarray, sr: int) -> Dict[str, float]:
    S = np.abs(np.fft.rfft(mono * np.hanning(len(mono))))
    f = np.fft.rfftfreq(len(mono), 1 / sr)
    p = S ** 2
    tot = np.sum(p) + 1e-12
    return {nm: float(np.sum(p[(f >= lo) & (f < hi)]) / tot) for nm, lo, hi in BANDS}


def _shelf_gain_filter(sig, sr, bands_gain_db):
    """Applique un gain par bande via somme de filtres passe-bande gainés.

    Approche douce : pour chaque bande, on isole (bandpass) et on ré-injecte avec
    un gain (delta) en plus du signal d'origine. Évite les artefacts d'un EQ raide.
    """
    from scipy.signal import butter, sosfilt
    out = sig.copy()
    for (nm, lo, hi), g_db in zip(BANDS, bands_gain_db):
        if abs(g_db) < 0.5:
            continue
        g = 10 ** (g_db / 20) - 1.0   # delta de gain
        lo_c = max(20, lo) / (sr / 2)
        hi_c = min(sr / 2 - 100, hi) / (sr / 2)
        if hi_c <= lo_c:
            continue
        sos = butter(2, [lo_c, hi_c], btype="band", output="sos")
        band = sosfilt(sos, sig)
        out = out + g * band
    return out


def _soft_limit(sig, ceiling=0.95, drive=1.0):
    """Limiteur soft tanh : tient le niveau sans clipper dur."""
    return np.tanh(sig * drive) / np.tanh(drive) * ceiling if drive > 1.0 else \
        np.clip(sig, -ceiling, ceiling)


def auto_master(mix: np.ndarray, sr: int = SR, genre: str = "default",
                strength: float = 0.7, verbose: bool = False) -> np.ndarray:
    """Masterise un mix stéréo (n,2). Corrige la balance vers la cible du genre.

    strength 0..1 : à quel point on corrige (0 = rien, 1 = matching complet).
    """
    target = TARGETS.get(genre, TARGETS["default"])
    mono = mix.mean(axis=1)
    bal = _band_energy(mono, sr)

    # gain correctif par bande = ratio cible/actuel, en dB, borné et adouci
    gains_db = []
    for nm, _, _ in BANDS:
        cur = max(bal[nm], 1e-4)
        ratio = target[nm] / cur
        g = 10 * np.log10(ratio)          # dB pour matcher l'énergie
        g = float(np.clip(g, -9, 6)) * strength  # borné : -9/+6 dB max
        gains_db.append(g)
    if verbose:
        print("balance:", {k: round(v, 3) for k, v in bal.items()})
        print("EQ dB  :", [round(g, 1) for g in gains_db])

    # applique l'EQ correctif par canal
    L = _shelf_gain_filter(mix[:, 0], sr, gains_db)
    R = _shelf_gain_filter(mix[:, 1], sr, gains_db)

    # nettoyage : high-pass sub-rumble (<30Hz)
    L = synth.highpass(L, 28, sr); R = synth.highpass(R, 28, sr)

    # --- contrôle des aigus (anti-criard) ---
    # 1. de-esser/de-harsh dynamique sur 6-10k si la présence dépasse la cible
    from scipy.signal import butter, sosfilt
    harsh_ratio = bal["pres"] / max(target["pres"], 1e-4)
    if harsh_ratio > 1.2:
        cut = float(np.clip(0.2 + 0.25 * (harsh_ratio - 1.2), 0.2, 0.6))
        sosp = butter(2, [5500 / (sr/2), 10000 / (sr/2)], btype="band", output="sos")
        L = L - cut * sosfilt(sosp, L); R = R - cut * sosfilt(sosp, R)
    # 2. low-pass de sécurité : un toit doux qui enlève l'agressivité au-dessus de 15k
    L = synth.lowpass(L, 15000, sr); R = synth.lowpass(R, 15000, sr)
    # 3. air-shelf NÉGATIF léger systématique (les synthés bruts sont criards)
    air_sos = butter(2, 8000 / (sr/2), btype="high", output="sos")
    L = L - 0.12 * sosfilt(air_sos, L); R = R - 0.12 * sosfilt(air_sos, R)

    out = np.stack([L, R], axis=1)

    # glue + niveau : compression douce sur la somme puis limiteur soft
    peak = np.max(np.abs(out)) + 1e-9
    out = out / peak * 0.9
    out = _soft_limit(out, ceiling=0.95, drive=1.4)
    # normalisation finale avec headroom
    peak = np.max(np.abs(out)) + 1e-9
    out = out / peak * 0.92
    return out


if __name__ == "__main__":
    # auto-test : masterise un rendu existant et compare la balance avant/après
    import wave
    path = sys.argv[1] if len(sys.argv) > 1 else "renders/g_drill/v1.wav"
    genre = sys.argv[2] if len(sys.argv) > 2 else "drill"
    with wave.open(path, "rb") as w:
        sr = w.getframerate(); n = w.getnframes()
        d = np.frombuffer(w.readframes(n), dtype="<i2").astype(float) / 32768
    if w.getnchannels() == 2:
        d = d.reshape(-1, 2)
    else:
        d = np.stack([d, d], axis=1)
    print("AVANT:", {k: round(v, 3) for k, v in _band_energy(d.mean(1), sr).items()})
    m = auto_master(d, sr, genre, verbose=True)
    print("APRÈS:", {k: round(v, 3) for k, v in _band_energy(m.mean(1), sr).items()})
    out = path.replace(".wav", "_mastered.wav")
    synth.write_wav(out, m, sr, autonorm=False)
    print("écrit:", out)
