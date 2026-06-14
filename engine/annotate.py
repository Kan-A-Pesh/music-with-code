"""
annotate.py — Annotation des morceaux générés pour le dataset de fine-tuning.

Chaque run de l'agent écrit un log dans renders/*/logs/v*.log.json avec un champ
`annotation` {rating, verdict, notes} vide. Ce script aide à les noter après
écoute, puis à exporter un dataset prêt pour le fine-tuning.

Usage :
  python engine/annotate.py list                  # liste tous les morceaux + statut
  python engine/annotate.py show <id>             # détail d'un morceau (résumé, tools)
  python engine/annotate.py rate <id> <1-5> [verdict] [-- notes...]
                                                  # note un morceau
  python engine/annotate.py export [out.jsonl]    # exporte le dataset (notés only)

L'id est le chemin relatif du log (ex renders/n3/logs/v1) ou son index dans la
liste. verdict = reussi|rate|moyen (libre). notes = feedback libre.
"""
from __future__ import annotations

import glob
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
LOG_GLOB = os.path.join(ROOT, "renders", "**", "logs", "*.log.json")


def _find_logs():
    return sorted(glob.glob(LOG_GLOB, recursive=True))


def _short(path):
    """renders/n3/logs/v1.log.json -> renders/n3/logs/v1"""
    return os.path.relpath(path, ROOT).replace(".log.json", "")


def _resolve(idx_or_path):
    logs = _find_logs()
    # par index
    if idx_or_path.isdigit():
        i = int(idx_or_path)
        if 0 <= i < len(logs):
            return logs[i]
    # par chemin (avec ou sans suffixe)
    for lg in logs:
        if _short(lg).endswith(idx_or_path.replace(".log.json", "")):
            return lg
    return None


def cmd_list():
    logs = _find_logs()
    if not logs:
        print("Aucun log. Génère d'abord des morceaux (agent/src/compose.ts).")
        return
    print(f"{'#':>3}  {'rating':^7} {'verdict':^8}  morceau")
    print("-" * 70)
    for i, lg in enumerate(logs):
        d = json.load(open(lg))
        a = d.get("annotation", {})
        r = a.get("rating")
        rating = f"{r}/5" if r else "—"
        verdict = a.get("verdict") or "—"
        title = d.get("result", {}).get("title", "?")
        wav = d.get("result", {}).get("wav", "")
        dur = d.get("result", {}).get("durationSec", "?")
        print(f"{i:>3}  {rating:^7} {verdict:^8}  {_short(lg)}")
        print(f"     « {title} » {dur}s — {os.path.relpath(wav, ROOT) if wav else ''}")
    noted = sum(1 for lg in logs if json.load(open(lg)).get("annotation", {}).get("rating"))
    print(f"\n{noted}/{len(logs)} morceaux notés.")


def cmd_show(idx):
    lg = _resolve(idx)
    if not lg:
        print(f"introuvable: {idx}"); return
    d = json.load(open(lg))
    r = d.get("result", {})
    print(f"=== {_short(lg)} ===")
    print(f"brief    : {d.get('brief')}")
    print(f"variation: {d.get('variation', '')[:120]}")
    print(f"titre    : {r.get('title')}  | {r.get('durationSec')}s | {r.get('tracks')} pistes")
    print(f"wav      : {os.path.relpath(r.get('wav',''), ROOT)}")
    print(f"validation: {'OK' if r.get('validationPassed') else 'KO'} en {r.get('validationRounds')} round(s)")
    print(f"coût     : {r.get('steps')} steps, {r.get('tokens')} tokens")
    tc = d.get("toolCalls", [])
    print(f"\ntool calls ({len(tc)}):")
    from collections import Counter
    for name, n in Counter(t["name"] for t in tc).most_common():
        print(f"   {n:>3}x {name}")
    a = d.get("annotation", {})
    print(f"\nannotation actuelle: rating={a.get('rating')} verdict='{a.get('verdict')}' notes='{a.get('notes')}'")


def cmd_rate(args):
    if len(args) < 2:
        print("usage: rate <id> <1-5> [verdict] [-- notes...]"); return
    lg = _resolve(args[0])
    if not lg:
        print(f"introuvable: {args[0]}"); return
    rating = int(args[1])
    verdict = ""
    notes = ""
    rest = args[2:]
    if "--" in rest:
        k = rest.index("--")
        head = rest[:k]; notes = " ".join(rest[k + 1:])
        if head:
            verdict = head[0]
    elif rest:
        verdict = rest[0]
    d = json.load(open(lg))
    d.setdefault("annotation", {})
    d["annotation"]["rating"] = rating
    if verdict:
        d["annotation"]["verdict"] = verdict
    if notes:
        d["annotation"]["notes"] = notes
    json.dump(d, open(lg, "w"), indent=2, ensure_ascii=False)
    print(f"noté {_short(lg)} : {rating}/5 verdict='{verdict}' notes='{notes}'")


def cmd_export(out):
    """Exporte un JSONL : 1 ligne par morceau noté, format prêt fine-tuning."""
    out = out or os.path.join(ROOT, "renders", "dataset.jsonl")
    logs = _find_logs()
    n = 0
    with open(out, "w") as f:
        for lg in logs:
            d = json.load(open(lg))
            a = d.get("annotation", {})
            if not a.get("rating"):
                continue
            # format : brief + plan d'actions de l'agent + annotation
            rec = {
                "brief": d.get("brief"),
                "variation": d.get("variation"),
                "tool_calls": d.get("toolCalls"),
                "result": {k: d.get("result", {}).get(k) for k in
                           ("title", "durationSec", "tracks", "validationPassed")},
                "rating": a.get("rating"),
                "verdict": a.get("verdict"),
                "notes": a.get("notes"),
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    print(f"exporté {n} morceaux notés -> {os.path.relpath(out, ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__); sys.exit()
    cmd = sys.argv[1]
    if cmd == "list":
        cmd_list()
    elif cmd == "show":
        cmd_show(sys.argv[2])
    elif cmd == "rate":
        cmd_rate(sys.argv[2:])
    elif cmd == "export":
        cmd_export(sys.argv[2] if len(sys.argv) > 2 else None)
    else:
        print(__doc__)
