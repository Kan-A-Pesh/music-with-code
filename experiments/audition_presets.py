"""
audition_presets.py — Banc d'audition de TOUS les presets/samples.

But : entendre chaque instrument isolé pour repérer ceux qui sonnent mal (bruit,
criard, transposition ratée, niveau). Pas une musique : une suite de sons
étiquetés. Chaque preset joue : une note tenue (C4) puis un petit motif + un
accord, pour juger le timbre sur toute sa tessiture.

Génère un WAV par catégorie (samples / synthés) ET un WAV global, + un index
texte de l'ordre de passage.

Usage : .venv/bin/python experiments/audition_presets.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
import synth
from song import Song, Track, Note
from render import render_song
import presets

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)


def audition_phrase(start_beat: float) -> list:
    """Notes de test pour UN instrument : note tenue + motif + accord."""
    ev = []
    b = start_beat
    # note tenue C4 (juger le timbre/sustain)
    ev.append(Note(60, b, 1.5, 0.8))
    # petit motif montant (juger la transposition sur la tessiture)
    for i, p in enumerate([60, 64, 67, 72]):
        ev.append(Note(p, b + 2 + i * 0.4, 0.35, 0.8))
    # accord (juger le rendu polyphonique)
    for p in [60, 64, 67]:
        ev.append(Note(p, b + 4, 1.5, 0.7))
    return ev, b + 6  # durée d'un slot = 6 beats


def render_category(name: str, preset_names: list, tempo=100):
    """Rend une suite : chaque preset joue la phrase de test à la suite."""
    print(f"\n[{name}] {len(preset_names)} presets")
    index = []
    cursor = 0.0
    s = Song(tempo=tempo, name=f"audition_{name}")
    s.automaster = False  # on veut entendre les sons BRUTS, sans mastering
    for pname in preset_names:
        try:
            instr = presets.get_preset(pname)
        except KeyError as e:
            print(f"   skip {pname}: {e}"); continue
        ev, nxt = audition_phrase(cursor)
        t = Track(pname, instr)
        t.events = ev
        s.tracks.append(t)
        index.append((round(cursor * 60 / tempo, 1), pname))
        cursor = nxt
        print(f"   {index[-1][0]:6.1f}s  {pname}")
    # toutes les pistes jouent à des temps différents -> une seule timeline
    audio = render_song(s)
    synth.write_wav(R(f"audition_{name}.wav"), audio, autonorm=True)
    return index


def render_drumkit():
    """Le kit 808 : chaque pièce frappée 2x, étiquetée par position."""
    s = Song(tempo=100, name="audition_drumkit"); s.automaster = False
    try:
        kit = presets.get_preset("drumkit_808")
    except KeyError:
        print("pas de drumkit_808"); return []
    t = Track("drumkit", kit)
    pieces = [(36, "kick"), (38, "snare"), (39, "clap"), (42, "hat_closed"),
              (46, "hat_open"), (37, "rimshot"), (41, "tom_low"),
              (45, "tom_mid"), (48, "tom_high")]
    cursor = 0.0; index = []
    for midi, label in pieces:
        for k in range(2):
            t.events.append(Note(midi, cursor + k * 0.5, 0.4, 0.9))
        index.append((round(cursor * 0.6, 1), label))
        cursor += 2
    s.tracks = [t]
    audio = render_song(s)
    synth.write_wav(R("audition_drumkit.wav"), audio, autonorm=True)
    print("\n[drumkit_808]", [p[1] for p in index])
    return index


if __name__ == "__main__":
    cat = presets.list_presets()
    idx = {}
    idx["samples"] = render_category("samples", cat["samples_acoustic"])
    idx["synth"] = render_category("synth", cat["synth"])
    idx["drumkit"] = render_drumkit()

    # index texte récapitulatif
    lines = ["# Banc d'audition — ordre de passage (timecodes)\n"]
    for catname, items in idx.items():
        lines.append(f"\n## {catname}  (renders/audition_{catname}.wav)")
        for tc, name in items:
            lines.append(f"- {tc:6.1f}s  {name}")
    with open(R("audition_INDEX.md"), "w") as f:
        f.write("\n".join(lines))
    print("\n=== index: renders/audition_INDEX.md ===")
    print("WAV: audition_samples.wav, audition_synth.wav, audition_drumkit.wav")
