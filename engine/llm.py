"""
llm.py — Pont vers un LLM (Claude) pour les décisions de COMPOSITION.

Philosophie (cf. tension_les_trois_piliers.md + leçon d'un projet précédent :
"LLM en composition libre = chaos sans âme") :

    Le LLM ne compose PAS note par note. Il prend les décisions de HAUT NIVEAU
    — structure adaptée au genre, progression d'accords, mood, où poser les
    tensions expressives — et ce sont nos RÈGLES VALIDÉES (voicing, melody,
    rhythm) qui réalisent ces décisions en audio. On combine le goût contextuel
    du LLM et la fiabilité de nos garde-fous.

Implémentation : appel du `claude` CLI en mode headless (`-p`), reproductible et
sans clé API (utilise l'auth de la session). On force une sortie JSON via
`--output-format json` puis on extrait le JSON du champ `.result` (le flag
`--json-schema` du CLI s'est révélé non fiable, on valide donc côté Python).

⚠️ Coût/latence : ~0,1 $ et ~20-30 s par appel. Appels SÉQUENTIELS uniquement
(plusieurs `claude -p` en parallèle => OOM). On fait 1 appel = 1 plan complet.
"""

from __future__ import annotations

import json
import re
import subprocess
from typing import Any, Optional


class LLMError(RuntimeError):
    pass


def _extract_json(text: str) -> Any:
    """Extrait le premier objet/tableau JSON d'un texte (gère ```json ... ```)."""
    text = text.strip()
    # bloc ```json ... ```
    m = re.search(r"```(?:json)?\s*(\{.*\}|\[.*\])\s*```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    # sinon, premier { ... } équilibré
    start = text.find("{")
    if start == -1:
        start = text.find("[")
    if start == -1:
        raise LLMError(f"Pas de JSON trouvé dans la réponse:\n{text[:400]}")
    # parse en cherchant la fin équilibrée
    depth = 0
    in_str = False
    esc = False
    open_ch = text[start]
    close_ch = "}" if open_ch == "{" else "]"
    for i in range(start, len(text)):
        c = text[i]
        if esc:
            esc = False; continue
        if c == "\\":
            esc = True; continue
        if c == '"':
            in_str = not in_str
        elif not in_str:
            if c == open_ch:
                depth += 1
            elif c == close_ch:
                depth -= 1
                if depth == 0:
                    return json.loads(text[start:i + 1])
    raise LLMError("JSON non équilibré dans la réponse.")


def call_claude(prompt: str, system: Optional[str] = None,
                model: str = "sonnet", timeout: int = 180) -> str:
    """Appelle `claude -p` et retourne le texte du résultat (champ .result)."""
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--model", model]
    if system:
        cmd += ["--append-system-prompt", system]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise LLMError(f"claude CLI timeout après {timeout}s")
    if proc.returncode != 0:
        raise LLMError(f"claude CLI exit {proc.returncode}: {proc.stderr[:400]}")
    try:
        envelope = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise LLMError(f"Sortie CLI non-JSON:\n{proc.stdout[:400]}")
    if envelope.get("is_error"):
        raise LLMError(f"Erreur API: {envelope.get('result', '')[:400]}")
    return envelope.get("result", "")


def call_json(prompt: str, system: Optional[str] = None,
              model: str = "sonnet", timeout: int = 180,
              retries: int = 2) -> Any:
    """Comme call_claude mais parse et retourne l'objet JSON de la réponse.

    Réessaie si le parsing échoue (en rappelant avec une consigne plus stricte).
    """
    last_err = None
    p = prompt
    for attempt in range(retries + 1):
        text = call_claude(p, system=system, model=model, timeout=timeout)
        try:
            return _extract_json(text)
        except (LLMError, json.JSONDecodeError) as e:
            last_err = e
            p = (prompt + "\n\nIMPORTANT : réponds UNIQUEMENT avec l'objet JSON "
                 "valide, sans texte autour, sans markdown, sans commentaire.")
    raise LLMError(f"JSON invalide après {retries+1} tentatives: {last_err}")


if __name__ == "__main__":
    # self-test : un mini-appel structuré
    schema_hint = ('{"key": "...", "tempo": <int>, '
                   '"progression": ["I","V",...]}')
    out = call_json(
        f"Tu es compositeur. Donne une progression lo-fi en La mineur. "
        f"Réponds UNIQUEMENT en JSON de forme {schema_hint}.")
    print("OK, JSON reçu :", json.dumps(out, ensure_ascii=False)[:300])
