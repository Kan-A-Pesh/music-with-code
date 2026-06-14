/**
 * logger.ts — Capture des conversations de composition pour dataset/fine-tuning.
 *
 * Chaque run de l'agent est sauvegardé en JSON (machine, pour entraînement) ET
 * en Markdown (lisible, pour annoter à la main). Objectif : constituer un corpus
 * de conversations "réussies" vs "ratées" pour fine-tuner plus tard un modèle
 * custom qui sait raisonner pour composer la meilleure musique possible.
 *
 * Le champ `annotation` (rating/notes) est laissé vide à remplir par l'humain
 * après écoute. On ne jette RIEN : un run raté est aussi précieux qu'un réussi.
 */

import { writeFileSync, mkdirSync } from 'node:fs';
import * as path from 'node:path';

export interface RunLog {
  timestamp: string;
  brief: string;
  variation: string;
  model: string;
  system: string;            // prompt système complet (doc API incluse)
  messages: any[];           // toute la conversation (user + assistant + tool calls/results)
  toolCalls: { name: string; args: any; result: any }[];  // extrait à plat, lisible
  result: {
    title?: string;
    wav: string;
    songJson: string;
    durationSec?: number;
    tracks?: number;
    validationRounds: number;
    validationPassed: boolean;
    residualIssues: string[];
    steps: number;
    tokens: number;
    wallSec: number;
    finalText: string;
  };
  annotation: {              // à remplir après écoute
    rating: number | null;   // 1-5, null = pas encore noté
    verdict: string;         // "réussi" | "raté" | ""
    notes: string;           // feedback libre (ce qui sonne bien/mal)
  };
}

/** Extrait les (tool, args, result) à plat depuis les messages AI SDK. */
export function extractToolCalls(messages: any[]): { name: string; args: any; result: any }[] {
  const calls: { name: string; args: any; result: any }[] = [];
  const pending = new Map<string, { name: string; args: any }>();
  for (const m of messages) {
    const content = Array.isArray(m.content) ? m.content : [];
    for (const part of content) {
      if (part.type === 'tool-call')
        pending.set(part.toolCallId, { name: part.toolName, args: part.input ?? part.args });
      else if (part.type === 'tool-result') {
        const c = pending.get(part.toolCallId);
        calls.push({ name: c?.name ?? part.toolName ?? '?', args: c?.args,
          result: part.output ?? part.result });
      }
    }
  }
  return calls;
}

function toMarkdown(log: RunLog): string {
  const L: string[] = [];
  L.push(`# Composition log — ${log.result.title ?? log.brief}`);
  L.push(`\n- **Brief** : ${log.brief}`);
  L.push(`- **Variation** : ${log.variation}`);
  L.push(`- **Modèle** : ${log.model}`);
  L.push(`- **Date** : ${log.timestamp}`);
  L.push(`- **Résultat** : ${log.result.wav}`);
  L.push(`- **Durée audio** : ${log.result.durationSec ?? '?'}s | pistes : ${log.result.tracks ?? '?'}`);
  L.push(`- **Validation** : ${log.result.validationPassed ? '✓ passée' : '✗ échouée'} en ${log.result.validationRounds} round(s)`);
  if (log.result.residualIssues.length) L.push(`- **Problèmes résiduels** : ${log.result.residualIssues.join(' ; ')}`);
  L.push(`- **Coût** : ${log.result.steps} steps, ${log.result.tokens} tokens, ${log.result.wallSec}s`);
  L.push(`\n## Annotation (à remplir après écoute)`);
  L.push(`- Rating : ${log.annotation.rating ?? '_(non noté)_'} / 5`);
  L.push(`- Verdict : ${log.annotation.verdict || '_(à remplir)_'}`);
  L.push(`- Notes : ${log.annotation.notes || '_(à remplir)_'}`);
  L.push(`\n## Séquence d'actions de l'agent (${log.toolCalls.length} tool calls)`);
  for (const c of log.toolCalls) {
    const a = JSON.stringify(c.args);
    L.push(`- \`${c.name}(${a.length > 160 ? a.slice(0, 160) + '…' : a})\``);
  }
  L.push(`\n## Résumé final de l'agent\n\n${log.result.finalText}`);
  return L.join('\n');
}

/** Écrit le log JSON + MD à côté du rendu. */
export function saveRunLog(outBase: string, log: RunLog): void {
  const dir = path.dirname(outBase);
  const logDir = path.join(dir, 'logs');
  mkdirSync(logDir, { recursive: true });
  const base = path.join(logDir, path.basename(outBase));
  writeFileSync(`${base}.log.json`, JSON.stringify(log, null, 2));
  writeFileSync(`${base}.log.md`, toMarkdown(log));
}
