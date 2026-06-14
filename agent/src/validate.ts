/**
 * validate.ts — Validation PROGRAMMATIQUE d'un Song (PostHook style Cursor).
 *
 * Quand l'agent déclare avoir fini, on lance ces vérifications automatiquement.
 * Si des erreurs bloquantes sont trouvées, on les renvoie à l'agent qui doit
 * corriger AVANT que la musique ne soit livrée. Les warnings sont signalés mais
 * non bloquants.
 *
 * C'est le garde-fou qui ne dépend pas de la bonne volonté de l'agent : il
 * s'exécute en code, pas en "s'il-te-plaît vérifie".
 */

import type { Song, Track, Note, Event } from './tools.ts';

/** Garde uniquement les notes (ignore les clips audio) d'une piste. */
function noteEvents(t: Track): Note[] {
  return t.events.filter((e): e is Note => !('kind' in e) || e.kind === 'note') as Note[];
}
/** Durée effective d'un event (clip = ~1 beat faute de mieux). */
function evEnd(e: Event): number {
  return e.start + ((e as any).dur ?? 1);
}

export interface Issue { level: 'error' | 'warning'; track?: string; message: string }

// Classes de hauteur par gamme (intervalles depuis la tonique) — pour la
// validation tonale. Miroir de lib/theory.py SCALES.
const SCALE_PCS: Record<string, Set<number>> = Object.fromEntries(
  Object.entries({
    major: [0, 2, 4, 5, 7, 9, 11], ionian: [0, 2, 4, 5, 7, 9, 11],
    natural_minor: [0, 2, 3, 5, 7, 8, 10], aeolian: [0, 2, 3, 5, 7, 8, 10],
    dorian: [0, 2, 3, 5, 7, 9, 10], phrygian: [0, 1, 3, 5, 7, 8, 10],
    lydian: [0, 2, 4, 6, 7, 9, 11], mixolydian: [0, 2, 4, 5, 7, 9, 10],
    locrian: [0, 1, 3, 5, 6, 8, 10],
    minor_pentatonic: [0, 3, 5, 7, 10], major_pentatonic: [0, 2, 4, 7, 9],
    blues: [0, 3, 5, 6, 7, 10], harmonic_minor: [0, 2, 3, 5, 7, 8, 11],
    melodic_minor: [0, 2, 3, 5, 7, 9, 11],
  }).map(([k, v]) => [k, new Set(v)]),
);
const KEY_PC: Record<string, number> = {
  C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5, 'F#': 6, Gb: 6,
  G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11,
};

/** Proportion de notes tombant sur un temps fort (start entier). */
function strongBeatPct(t: Track): number {
  const ev = noteEvents(t);
  if (!ev.length) return 1;
  const on = ev.filter(n => Math.abs(n.start - Math.round(n.start)) < 1e-6).length;
  return on / ev.length;
}

function overlaps(t: Track): number {
  const s = noteEvents(t).sort((a, b) => a.start - b.start);
  let c = 0;
  for (let i = 0; i < s.length - 1; i++)
    if (s[i].start + s[i].dur > s[i + 1].start + 0.01) c++;
  return c;
}

function lastBeat(song: Song): number {
  let end = 0;
  for (const t of song.tracks)
    for (const e of t.events) end = Math.max(end, evEnd(e));
  return end;
}

/**
 * Valide un Song. Retourne la liste des problèmes (vide = OK).
 * @param minBeats durée minimale attendue en beats (def 48 = ~16 mesures)
 */
export function validateSong(song: Song, minBeats = 96): Issue[] {
  const issues: Issue[] = [];
  const names = song.tracks.map(t => t.name.toLowerCase());

  // 1. structure minimale — un morceau COMPLET a au moins 4 pistes
  if (song.tracks.length < 4)
    issues.push({ level: 'error', message: `Seulement ${song.tracks.length} piste(s). Un morceau COMPLET a au moins 4 pistes (ex batterie + basse + accords/harmonie + mélodie, idéalement une 5e couche : pad/contre-chant/perc). Étoffe l'arrangement.` });

  const hasMelodic = song.tracks.some(t => /melod|lead|chord|piano|pad|key/i.test(t.name));
  if (!hasMelodic)
    issues.push({ level: 'error', message: 'Aucune piste mélodique/harmonique (mélodie, accords, pad). Ajoute au moins des accords et une mélodie.' });

  // 2. pistes vides
  for (const t of song.tracks)
    if (t.events.length === 0)
      issues.push({ level: 'error', track: t.name, message: `La piste "${t.name}" est vide (aucune note). Remplis-la ou supprime-la.` });

  // 3. ancrage mélodie / basse sur les temps forts (le bug "décalage")
  for (const t of song.tracks) {
    if (/melod|lead|bass|basse/i.test(t.name) && t.events.length >= 4) {
      const pct = strongBeatPct(t);
      if (pct < 0.4)
        issues.push({ level: 'error', track: t.name,
          message: `Piste "${t.name}" : seulement ${Math.round(pct * 100)}% des notes sur un temps fort (entier). ` +
            `Trop syncopée → elle "flotte" et se désynchronise. Réaligne les notes longues/accentuées sur les beats 0,1,2,3 (utilise get_melody qui ancre correctement).` });
    }
  }

  // 4. chevauchements excessifs (notes monophoniques qui se marchent dessus)
  for (const t of song.tracks) {
    if (/melod|lead|bass|basse/i.test(t.name)) {
      const ov = overlaps(t);
      if (ov > t.events.length * 0.25)
        issues.push({ level: 'warning', track: t.name,
          message: `Piste "${t.name}" : ${ov} chevauchements (notes qui débordent). Pour une ligne monophonique, raccourcis les durées.` });
    }
  }

  // 5. longueur / structure
  const lb = lastBeat(song);
  if (lb < minBeats)
    issues.push({ level: 'error',
      message: `Morceau trop court : ${lb.toFixed(0)} beats (~${(lb / 4).toFixed(0)} mesures). Vise au moins ${minBeats} beats (~${minBeats / 4} mesures) avec plusieurs sections et un arc d'énergie.` });

  if (song.sections.length < 2)
    issues.push({ level: 'warning', message: `Seulement ${song.sections.length} section(s) marquée(s). Documente la structure (intro/verse/chorus/bridge/outro) avec add_section et fais évoluer l'arrangement.` });

  // 5c. arrangement statique (anti-répétitif) : sur un morceau LONG, toutes les
  // pistes ne doivent pas jouer du début à la fin de façon uniforme. On vérifie
  // qu'au moins quelques pistes ont des entrées/sorties (silences structurels).
  if (lb >= 96) {
    let fullLength = 0;
    for (const t of song.tracks) {
      const ev = noteEvents(t);
      if (!ev.length) continue;
      const first = Math.min(...ev.map(n => n.start));
      const last = Math.max(...ev.map(n => n.start + n.dur));
      if (first < 8 && last > lb - 8) fullLength++;  // joue quasi tout du long
    }
    if (fullLength === song.tracks.length && song.tracks.length >= 4)
      issues.push({ level: 'warning',
        message: `Arrangement STATIQUE : les ${song.tracks.length} pistes jouent toutes du début à la fin → le morceau sonne répétitif. Fais ENTRER et SORTIR des éléments selon les sections (ex: intro = pad+piano seuls, ajoute drums/bass au développement, retire des couches au pont, climax = tout, outro = dépouillé). C'est le principe P10 (variation à l'échelle des sections).` });
  }

  // 5b. cohérence tonale : la plupart des notes doivent appartenir à la gamme.
  // (Les notes étrangères expressives sont VOULUES, donc on ne bloque que si une
  // MAJORITÉ est hors-gamme = mauvaise tonalité/erreur, pas de la couleur.)
  const scaleSet = SCALE_PCS[song.scale];
  if (scaleSet) {
    const rootPc = KEY_PC[song.key] ?? 0;
    for (const t of song.tracks) {
      if (/drum|perc/i.test(t.name) || t.instrument?.type === 'drums') continue;
      const notes = t.events.filter((e): e is any => !('kind' in e) || e.kind === 'note');
      if (notes.length < 6) continue;
      const out = notes.filter(n => !scaleSet.has(((n.pitch - rootPc) % 12 + 12) % 12)).length;
      const pct = out / notes.length;
      if (pct > 0.5)
        issues.push({ level: 'error', track: t.name,
          message: `Piste "${t.name}" : ${Math.round(pct * 100)}% des notes sont hors de la gamme ${song.key} ${song.scale}. ` +
            `Probablement une mauvaise tonalité ou des notes fausses. Garde les notes étrangères rares (passage/appoggiature) et reste majoritairement dans la gamme.` });
      else if (pct > 0.3)
        issues.push({ level: 'warning', track: t.name,
          message: `Piste "${t.name}" : ${Math.round(pct * 100)}% de notes hors-gamme (beaucoup pour des notes étrangères). Vérifie que c'est voulu.` });
    }
  }

  // 6. présence d'un minimum d'effets (un morceau "fini" en a)
  const totalFx = song.tracks.reduce((s, t) => s + t.fx.length, 0) + song.master_fx.length;
  if (totalFx === 0)
    issues.push({ level: 'warning', message: 'Aucun effet. Ajoute au moins reverb/delay sur la mélodie et une compression/eq au master pour un rendu fini.' });

  return issues;
}

/** Formate les issues en message destiné à l'agent. */
export function issuesToPrompt(issues: Issue[]): string {
  const errors = issues.filter(i => i.level === 'error');
  const warnings = issues.filter(i => i.level === 'warning');
  let msg = 'VALIDATION AUTOMATIQUE — ton morceau n\'est pas encore prêt à être livré.\n\n';
  if (errors.length) {
    msg += `ERREURS BLOQUANTES à corriger (${errors.length}) :\n`;
    errors.forEach((e, i) => msg += `${i + 1}. ${e.track ? `[${e.track}] ` : ''}${e.message}\n`);
  }
  if (warnings.length) {
    msg += `\nAméliorations conseillées (${warnings.length}) :\n`;
    warnings.forEach((w, i) => msg += `${i + 1}. ${w.track ? `[${w.track}] ` : ''}${w.message}\n`);
  }
  msg += '\nCorrige les erreurs bloquantes (et de préférence les améliorations), ' +
    'puis appelle render à nouveau. Tu peux modifier les pistes existantes en ' +
    'ajoutant/remplaçant des notes.';
  return msg;
}
