"""
Exp08 — Tension contrôlée (11e principe), pilotée par un "compositeur" (LLM).

But : combler la limite identifiée par l'utilisateur — le système ne produit
jamais de choc/tension. Ici, au lieu du random, c'est une DÉCISION musicale
(jouée par l'assistant en attendant un vrai appel LLM) qui place des tensions
volontaires PUIS leur résolution, encodées en TensionSpec (JSON reproductible).

A/B :
  A = lisse  : la version "principes" actuelle (Cmaj7-Am7-Dm7-G7, sage).
  B = tension: même morceau + tensions placées par le compositeur, chacune
               résolue. On veut entendre l'ÉMOTION ajoutée SANS casser.

Sortie : renders/08_tension_A_lisse.wav, renders/08_tension_B_tension.wav,
         renders/08_tension.spec.json (la décision du compositeur, éditable).
"""
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))
import numpy as np
import theory
from song import Song, Track, Note, FX
from render import render_to_wav
import melody as mel
import tension as ten

HERE = os.path.dirname(__file__)
R = lambda p: os.path.join(HERE, "..", "renders", p)

TEMPO = 75
BARS = 8
BPBAR = 4.0
ROOT = 60

# Progression lo-fi validée : Imaj7 - vi7 - ii7 - V7 (répétée 2x sur 8 mesures)
base_prog = theory.progression(ROOT, ["I", "vi", "ii", "V"], key="major", sevenths=True)
chords_per_bar = [base_prog[b % 4] for b in range(BARS)]


# ===========================================================================
# LE COMPOSITEUR (rôle tenu par l'assistant ; sera un appel LLM ensuite)
# ===========================================================================
# Raisonnement musical explicite, comme le produirait un LLM à qui on donne la
# progression et la consigne "ajoute de la tension expressive qui se résout" :
#
#  - Mesure 3 (Dm7, ii) : un V7 SECONDAIRE de l'accord suivant. L'accord suivant
#    est G7 (V). Donc V7/V = D7 → tire fortement vers G7. Crée un appel/poussée
#    juste avant la dominante. (tension harmonique forte, résolution immédiate)
#  - Mesure 4 (G7, V) : SUSPENSION sus4→3 sur la dominante. Retarde la tierce
#    (qui contient la sensible) pour intensifier la résolution vers le I qui
#    revient. (tension douce, résolution interne)
#  - Mesure 6 (Am7, vi) : EMPRUNT MODAL — un bVI (Abmaj) emprunté au mineur
#    parallèle, couleur douce-amère typique lo-fi/néo-soul. (couleur, pas
#    dissonance dure)
#  - Mesure 7 (Dm7) : RETARD — on retient une note de l'accord précédent au
#    downbeat puis on résout par pas. (frottement bref sur l'appui)
#  - Mélodie : une APPROACH NOTE chromatique en mesure 2, et une BLUE NOTE en
#    mesure 5 (résolues toutes deux par pas). (tension mélodique, idiome blues)
#
# Chaque choix respecte le contrat tension->résolution. Rien ne touche la
# tonalité globale : la tension est locale et toujours résolue.

spec = ten.TensionSpec(
    key="C", scale="major", root_midi=ROOT,
    rationale=("Tensions placées avant et sur la dominante pour intensifier le "
               "retour au I, plus une couleur modale (bVI) et des frottements "
               "mélodiques brefs (approach/blue). Toutes résolues localement."),
    events=[
        ten.TensionEvent("secondary_dominant", bar=2, strength=1.0,
                         note="V7/V (D7) sur 2e moitié de Dm7 -> tire vers G7"),
        ten.TensionEvent("suspension", bar=3, strength=1.0,
                         note="sus4->3 sur G7, retarde la sensible avant retour I"),
        ten.TensionEvent("modal_borrow", bar=5, strength=0.9,
                         params={"borrow": "bVI"},
                         note="bVI (Abmaj) emprunte au mineur parallele, doux-amer"),
        ten.TensionEvent("retard", bar=6, strength=0.8,
                         note="retient une note de l'accord precedent puis resout"),
        ten.TensionEvent("approach_note", bar=1, strength=1.0,
                         note="approche chromatique sous une note cible (melodie)"),
        ten.TensionEvent("blue_note", bar=4, strength=1.0,
                         note="blue note breve resolue par pas (idiome soul)"),
    ])


# ===========================================================================
# Construction des pistes
# ===========================================================================
EPIANO = {"type": "fm", "ratio": 2.0, "index": 2.2, "index_decay": 2.5,
          "a": 0.01, "d": 0.6, "s": 0.5, "r": 0.5, "amp": 0.4}
BASS = {"type": "fm", "ratio": 1.0, "index": 1.2, "index_decay": 1.0,
        "a": 0.005, "d": 0.25, "s": 0.6, "r": 0.15, "amp": 0.9}
MEL = {"type": "synth", "wave": "triangle", "cutoff": 2600, "q": 0.7,
       "a": 0.01, "d": 0.2, "s": 0.5, "r": 0.25, "amp": 0.5}


def build_chords(enriched):
    """enriched : sortie de apply_to_chords (ou grille simple). -> Track."""
    t = Track("chords", dict(EPIANO))
    t.fx = [FX("eq", {"highpass": 180}),
            FX("reverb", {"decay": 1.4, "mix": 0.22, "damp": 4500})]
    t.gain = 0.7
    for bar in range(BARS):
        b0 = bar * BPBAR
        segs = enriched[bar]["segments"]
        for k, (off, voicing) in enumerate(segs):
            # durée du segment = jusqu'au segment suivant ou fin de mesure
            nxt = segs[k + 1][0] if k + 1 < len(segs) else BPBAR
            dur = max(0.5, (nxt - off) * 0.95)
            for n in voicing:
                t.add(Note(int(n), b0 + off, dur, 0.55))
    return t


def build_bass(enriched):
    t = Track("bass", dict(BASS)); t.gain = 0.85
    t.fx = [FX("eq", {"lowpass": 2500})]
    for bar in range(BARS):
        b0 = bar * BPBAR
        # suit la fondamentale du PREMIER segment de la mesure (l'accord en vigueur)
        root = enriched[bar]["segments"][0][1][0] - 24
        t.add(Note(root, b0, 1.6, 0.9))
        # sur le 2e segment s'il existe (tension), suit sa fondamentale
        if len(enriched[bar]["segments"]) > 1:
            off, voic = enriched[bar]["segments"][1]
            t.add(Note(voic[0] - 24, b0 + off, BPBAR - off - 0.1, 0.75))
        else:
            t.add(Note(root + 7, b0 + 2.5, 0.6, 0.7))
    return t


def build_drums():
    # batterie simple commune (le sujet ici est l'harmonie/mélodie, pas le groove)
    rng = np.random.default_rng(1)
    t = Track("drums", {"type": "drums"}); t.gain = 0.9
    for bar in range(BARS):
        b0 = bar * BPBAR
        for kp in [0.0, 2.5]:
            t.add(Note(36, b0 + kp, 0.4, 0.95))
        for sp in [1.0, 3.0]:
            t.add(Note(38, b0 + sp + 0.02, 0.3, 0.85))
        for e in range(8):
            pos = e * 0.5 + (0.06 if e % 2 else 0)
            t.add(Note(42, b0 + pos, 0.12, 0.5 if e % 2 == 0 else 0.32))
    return t


def build_melody(with_tension: bool):
    rng = np.random.default_rng(7)
    t = Track("melody", dict(MEL)); t.gain = 0.6
    t.fx = [FX("delay", {"time_beats": 0.75, "feedback": 0.3, "mix": 0.2}),
            FX("reverb", {"decay": 1.6, "mix": 0.2, "damp": 5000})]
    SCALE = theory.SCALES["major"]
    phrase_grid = [0.0, 0.5, 1.0, 2.0, 2.5, 3.0, 4.0, 5.0, 5.5, 6.0, 7.0]

    def chord_fn_factory(base):
        def fn(b):
            bar = int((base + b) // BPBAR) % 4
            cm = base_prog[bar]
            return [SCALE.index((m - ROOT) % 12) for m in cm if (m - ROOT) % 12 in SCALE]
        return fn

    all_notes = []
    motif = None
    contours = ["arch", "ascending", "arch", "descending"]
    ranges = [6, 7, 9, 5]; lows = [0, 1, 2, 0]
    for ph in range(4):
        base = ph * 8
        cfg = mel.PhraseConfig(root_midi=72, scale_intervals=SCALE,
                               contour=contours[ph], range_degrees=ranges[ph],
                               low_degree=lows[ph], step_ratio=0.8, rest_prob=0.16)
        notes = mel.generate_phrase(phrase_grid, cfg, rng,
                                    chord_degrees_at=chord_fn_factory(base))
        if ph == 0:
            motif = notes
        elif ph == 3 and motif:
            notes = list(motif)
        for k, (b, m) in enumerate(notes):
            if m is None:
                continue
            nxt = notes[k+1][0] if k+1 < len(notes) else phrase_grid[-1] + 0.5
            dur = min(0.9, max(0.25, (nxt - b) * 0.9))
            strong = abs(b - round(b)) < 1e-6
            vel = 0.7 if strong else 0.55
            bb = b + (0.06 if not strong else 0.0)
            all_notes.append(Note(int(m), base + bb, dur, vel))

    if with_tension:
        all_notes = ten.decorate_melody(all_notes, spec, bpbar=BPBAR)
    t.events = all_notes
    return t


MASTER = [FX("saturate", {"drive": 1.4, "mix": 0.4}),
          FX("bitcrush", {"bits": 12}),
          FX("compressor", {"threshold_db": -16, "ratio": 2.5, "attack": 0.01,
                            "release": 0.12, "makeup_db": 3}),
          FX("eq", {"highpass": 35, "lowpass": 14000})]


def make_song(with_tension: bool) -> Song:
    s = Song(tempo=TEMPO, key="C", scale="major",
             name="tension_B" if with_tension else "tension_A")
    if with_tension:
        enriched = ten.apply_to_chords(chords_per_bar, spec)
    else:
        enriched = [{"segments": [(0.0, c)], "label": "base"} for c in chords_per_bar]
    s.tracks = [build_drums(), build_bass(enriched),
                build_chords(enriched), build_melody(with_tension)]
    s.master_fx = list(MASTER)
    return s


if __name__ == "__main__":
    with open(R("08_tension.spec.json"), "w") as f:
        json.dump(spec.to_dict(), f, indent=2)
    a = make_song(False); render_to_wav(a, R("08_tension_A_lisse.wav"))
    b = make_song(True);  render_to_wav(b, R("08_tension_B_tension.wav"))
    b.save(R("08_tension_B.song.json"))
    print("spec  :", os.path.relpath(R("08_tension.spec.json")))
    print("A lisse:", os.path.relpath(R("08_tension_A_lisse.wav")))
    print("B tens :", os.path.relpath(R("08_tension_B_tension.wav")))
    print("\nDécisions du compositeur :")
    for e in spec.events:
        print(f"  bar{e.bar}: {e.type:20s} — {e.note}")
