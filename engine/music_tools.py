"""
music_tools.py — Helpers musicaux exposés à l'agent TS via CLI JSON.

Usage : python engine/music_tools.py <fonction> '<json_args>'
Retourne du JSON sur stdout. Permet à l'agent (TypeScript) d'appeler nos règles
validées (theory, voicing, melody) sans les réimplémenter.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "knowledge"))
import numpy as np
import theory
import voicing as vo
import melody as mel

KEY_TO_MIDI = {"C":60,"Db":61,"C#":61,"D":62,"Eb":63,"D#":63,"E":64,"F":65,
               "Gb":66,"F#":66,"G":67,"Ab":68,"G#":68,"A":69,"Bb":70,"A#":70,"B":71}

def progression_voiced(args):
    """Progression romaine -> accords voice-leades (notes MIDI par mesure)."""
    root = KEY_TO_MIDI.get(args["key"], 60)
    key = "major" if args.get("scale","major") in ("major","ionian","lydian","mixolydian") else "minor"
    romans = args["romans"]
    raw = theory.progression(root, romans, key=key, sevenths=args.get("sevenths", True))
    v0 = vo.initial_voicing(raw[0], center=args.get("center", 64))
    led = vo.lead_voicings(raw, v0)
    return {"voicings": [list(map(int,v)) for v in led],
            "raw": [list(map(int,c)) for c in raw]}

def scale_notes(args):
    root = KEY_TO_MIDI.get(args["key"], 60)
    return {"notes": list(map(int, theory.scale(root, args.get("scale","major"), args.get("octaves",1))))}

def melody_phrase(args):
    """Genere une phrase melodique dirigee + notes etrangeres expressives."""
    rng = np.random.default_rng(args.get("seed", 7))
    root = KEY_TO_MIDI.get(args["key"], 60) + args.get("octave_offset", 12)
    SCALE = theory.SCALES.get(args.get("scale","major"))
    voicings = args["voicings"]  # liste de listes MIDI (1 par mesure)
    bpbar = args.get("bpbar", 4.0)
    grid = args.get("grid", [0.0,0.5,1.0,2.0,2.5,3.0])
    contour = args.get("contour","arch")
    def chord_at(beat):
        bar = int(beat // bpbar) % len(voicings)
        return voicings[bar]
    cfg = mel.PhraseConfig(root_midi=root, scale_intervals=SCALE, contour=contour,
                           range_degrees=args.get("range_degrees",7),
                           low_degree=args.get("low_degree",0),
                           step_ratio=args.get("step_ratio",0.8),
                           rest_prob=args.get("rest_prob",0.2))
    notes = mel.generate_phrase(grid, cfg, rng, chord_degrees_at=chord_at)
    if args.get("expressive", True):
        notes = mel.add_expressive_tones(notes, chord_at, SCALE, root, rng,
                    climax_beat=args.get("climax_beat"),
                    appoggiatura_at_climax=args.get("climax_beat") is not None)
    # calcule des DURÉES suggérées : chaque note tient jusqu'à la suivante,
    # plafonnée par max_dur. legato=True (ambient/lent) = notes longues tenues ;
    # sinon on laisse un peu de respiration (90% de l'écart).
    pairs = [(float(b), int(m)) for b, m in notes if m is not None]
    pairs.sort()
    legato = args.get("legato", False)
    max_dur = args.get("max_dur", 8.0 if legato else 0.95)
    fill = 0.98 if legato else 0.9
    out = []
    for i, (b, m) in enumerate(pairs):
        nxt = pairs[i+1][0] if i+1 < len(pairs) else b + (max_dur if legato else 0.5)
        dur = min(max_dur, max(0.2, (nxt - b) * fill))
        out.append({"pitch": m, "start": b, "dur": round(dur, 3)})
    return {"notes": out}

def list_presets(args):
    """Catalogue des instruments disponibles (samples réels + synthés)."""
    import presets
    return presets.list_presets()


def get_preset(args):
    """Résout un preset nommé en dict instrument prêt pour add_track."""
    import presets
    try:
        return {"ok": True, "instrument": presets.get_preset(args["name"])}
    except KeyError as e:
        return {"ok": False, "error": str(e)}


FUNCS = {"progression_voiced": progression_voiced, "scale_notes": scale_notes,
         "melody_phrase": melody_phrase, "list_presets": list_presets,
         "get_preset": get_preset}

if __name__ == "__main__":
    fn = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    print(json.dumps(FUNCS[fn](args)))
