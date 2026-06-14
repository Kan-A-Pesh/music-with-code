/**
 * compose.ts — Harnais de l'agent compositeur musical.
 *
 * L'agent est un producteur sur un DAW : on lui donne la doc API musicale en
 * contexte + un brief, il compose en appelant les tools (set_song_meta,
 * add_track, get_progression, get_melody, add_notes, add_fx, render).
 *
 * Usage :
 *   node --env-file=../.env src/compose.ts "lo-fi nostalgique pluvieux" -n 3
 *   options : -n <versions> (def 1), --model <id>, --out <base>, --steps <n>
 *
 * -n génère plusieurs versions DIFFÉRENTES (seeds + température variées),
 * SÉQUENTIELLEMENT (jamais en parallèle), pour que l'humain choisisse.
 */

import 'dotenv/config';
import { generateText, stepCountIs } from 'ai';
import { readFileSync, mkdirSync } from 'node:fs';
import * as path from 'node:path';
import { emptySong, makeTools, type Song } from './tools.ts';
import { validateSong, issuesToPrompt } from './validate.ts';
import { saveRunLog, extractToolCalls } from './logger.ts';

const ROOT = path.resolve(import.meta.dirname, '..', '..');
const API_DOC = readFileSync(path.join(ROOT, 'docs', 'MUSIC_API.md'), 'utf-8');

const SYSTEM = `Tu es un producteur de musique expert qui compose sur un DAW \
piloté par du code. Tu produis de la musique MULTIPISTE, ÉDITABLE et qui SONNE \
BIEN — pas un spectrogramme, mais une vraie composition note par note, piste par \
piste, avec des effets.

Tu disposes d'une documentation complète de l'API musicale (ci-dessous). Tu DOIS \
la suivre précisément : noms d'instruments, params d'effets, format des notes \
(temps en BEATS, pitch MIDI, vel 0..1).

MÉTHODE DE COMPOSITION (suis cet ordre) :
0. list_presets EN PREMIER : découvre les instruments disponibles. PRIVILÉGIE les
presets (add_track_preset) aux instruments bruts (add_track) — les presets
"samples_acoustic" sont de VRAIS instruments échantillonnés (piano, violin, cello,
guitar_electric, bass_electric, rhodes, organ...) qui sonnent RÉALISTES, et
"drumkit_808" est une vraie TR-808. Les synthés bruts sonnent criards : ne les
utilise que pour le côté électronique assumé (leads/pads/basses synth), via les
presets synth calibrés (supersaw_lead, reese_bass, dreamy_pad...). Pour une
batterie réaliste, utilise add_track_preset(name="drumkit_808").
1. set_song_meta (tempo, tonalité, gamme adaptés au genre/mood).
2. Pour l'harmonie : get_progression (chiffrage romain) → tu reçois des accords \
VOICE-LEADÉS (voix qui bougent peu). Pose-les sur une piste d'accords avec \
add_notes. NE plaque JAMAIS des accords bruts toi-même : passe par get_progression.
3. Pour la mélodie : UTILISE TOUJOURS get_melody (avec un climax_beat pour une \
appoggiature expressive) — il ancre correctement les notes sur l'harmonie. Ne \
pose PAS les notes mélodiques "à la main" avec des timings au hasard : c'est la \
cause n°1 d'une mélodie qui "flotte"/se désynchronise. get_melody te renvoie des \
notes {pitch,start} déjà bien placées ; calcule juste la durée de chaque note \
(= jusqu'au start de la suivante, plafonnée ~0.9) puis add_notes. RÈGLE D'OR : la \
majorité des notes mélodiques (surtout les longues) doivent tomber sur un TEMPS \
FORT (start entier : 0,1,2,3...), les contretemps (.5) réservés aux notes de \
passage courtes. Une mélodie trop syncopée sonne "décalée".
3b. AVANT de rendre, appelle check_mix sur "melody" et sur "bass". S'il signale \
un warning (trop peu de notes sur les temps forts, chevauchements), CORRIGE \
(régénère la mélodie ou réaligne les notes longues sur les temps) avant render.
4. Basse : ancre la fondamentale de chaque accord sur le temps 1.
5. Batterie : groove adapté au genre (voir recettes), avec humanisation (varie \
les vélocités, swing si le genre le demande).
6. Effets : sur les pistes (reverb/delay sur mélodie, eq sur basse) et au master \
(compression + eq + saturation/bitcrush pour lo-fi).
7. Structure : construis plusieurs sections avec un ARC D'ÉNERGIE (intro douce → \
montée → climax unique vers les 2/3 → résolution). Ajoute/retire des éléments \
entre sections (add_section pour documenter).
8. render quand c'est prêt.

PRINCIPES CLÉS (détaillés dans la doc) : contour mélodique avec climax unique, \
70-80% de mouvement conjoint, notes d'accord sur les temps forts, motif répété \
varié, respiration (silences), humanisation corrélée (timing+vélocité ensemble, \
jamais l'un sans l'autre), voice leading obligatoire, appoggiature au climax.

Compose un morceau COMPLET et abouti : au moins 5 pistes, ~32-64 mesures \
structurées (1min30 à 2min30), plusieurs sections distinctes (intro / \
développement / climax vers les 2/3 / outro) avec un vrai arc d'énergie — pas \
une boucle de 8 mesures répétée, et surtout PAS une esquisse courte. \
ANTI-RÉPÉTITIF (crucial sur un morceau long) : ne fais PAS jouer toutes les \
pistes du début à la fin à l'identique. Fais ENTRER et SORTIR des couches selon \
les sections — ex : intro = pad + piano seuls ; développement = + basse + \
batterie ; pont/breakdown = retire la batterie ou la basse ; climax = tout + \
contre-chant ; outro = dépouillé. Varie aussi les motifs entre sections (fills, \
variations rythmiques) plutôt que copier-coller. C'est ce qui empêche le morceau \
de "tourner en boucle". Tu ne peux pas écouter : sois rigoureux, c'est un humain \
qui jugera. Quand tu as rendu, termine par un court résumé de tes choix \
(genre, tonalité, structure, ce qui fait l'émotion).

=== DOCUMENTATION API MUSICALE ===
${API_DOC}`;

interface Opts { brief: string; n: number; model: string; outDir: string; steps: number }

function parseArgs(): Opts {
  const a = process.argv.slice(2);
  const brief = a.find(x => !x.startsWith('-')) || 'lo-fi chill';
  const get = (flag: string, def: string) => {
    const i = a.indexOf(flag); return i >= 0 ? a[i + 1] : def;
  };
  return {
    brief,
    n: parseInt(get('-n', '1')),
    // DeepSeek V3.2 = modèle par défaut : benchmark 2026-06-08 → meilleur que
    // Sonnet sur rythme+mélodie ET ~15× moins cher. (--model pour surcharger)
    model: get('--model', 'deepseek/deepseek-v3.2'),
    outDir: get('--out', path.join(ROOT, 'renders', 'agent')),
    steps: parseInt(get('--steps', '40')),
  };
}

async function composeOne(opts: Opts, version: number): Promise<void> {
  const song: Song = emptySong();
  const outBase = path.join(opts.outDir, `v${version}`);
  mkdirSync(opts.outDir, { recursive: true });
  const logs: string[] = [];
  const log = (s: string) => { logs.push(s); process.stdout.write(`  [v${version}] ${s}\n`); };

  // chaque version : un CARACTÈRE différent, mais TOUJOURS un morceau COMPLET
  // (≥ 5-6 pistes, ≥ ~32 mesures / 1min30, plusieurs sections avec arc d'énergie).
  // La diversité vient du mood / des instruments / de l'énergie, JAMAIS de la taille.
  const COMPLET = ' IMPÉRATIF : morceau COMPLET et abouti — au moins 5 pistes, ' +
    '≥ 32 mesures (vise 1min30-2min30), plusieurs sections (intro/développement/' +
    'climax/outro) avec un arc d\'énergie. Ce n\'est PAS une esquisse.';
  const variation = (version === 1
    ? 'Compose ta MEILLEURE version, équilibrée et riche.'
    : version === 2
    ? 'Compose une variante au caractère plus INTIME/atmosphérique (instrumentation ' +
      'plus douce, espace, mais TOUJOURS un morceau complet et étoffé).'
    : 'Compose une variante plus DENSE et énergique (plus de couches, mouvement, ' +
      'contre-chants).') + COMPLET;

  const tools = makeTools(song, outBase, log);

  console.log(`\n=== Version ${version}/${opts.n} : « ${opts.brief} » ===`);
  const t0 = Date.now();

  // conversation persistante : on garde l'historique pour les rounds de correction
  const messages: any[] = [{
    role: 'user',
    content: `Brief : ${opts.brief}\n\n${variation}\n\nSeed de variation : ${version * 17}. ` +
      `Compose maintenant en appelant les tools, puis render.`,
  }];

  const MAX_ROUNDS = 3;
  let totalTokens = 0, totalSteps = 0, lastText = '';
  let rounds = 0, passed = false, residual: string[] = [];
  for (let round = 1; round <= MAX_ROUNDS; round++) {
    rounds = round;
    const res = await generateText({
      model: opts.model as any,
      system: SYSTEM,
      messages,
      tools,
      stopWhen: stepCountIs(opts.steps),
      temperature: version === 1 ? 0.6 : 0.85,
    });
    totalTokens += res.usage?.totalTokens ?? 0;
    totalSteps += res.steps.length;
    lastText = res.text || lastText;
    // accumule la réponse de l'agent dans l'historique
    messages.push(...res.response.messages);

    // --- POSTHOOK : validation programmatique (style Cursor) ---
    const issues = validateSong(song);
    const errors = issues.filter(i => i.level === 'error');
    if (errors.length === 0) {
      passed = true;
      const warn = issues.filter(i => i.level === 'warning');
      console.log(`  [v${version}] ✓ validation OK (round ${round})` +
        (warn.length ? ` — ${warn.length} warning(s) non bloquant(s)` : ''));
      break;
    }
    console.log(`  [v${version}] ✗ validation round ${round} : ${errors.length} erreur(s), on renvoie à l'agent`);
    errors.forEach(e => console.log(`      - ${e.track ? `[${e.track}] ` : ''}${e.message.slice(0, 90)}`));
    if (round === MAX_ROUNDS) {
      residual = errors.map(e => (e.track ? `[${e.track}] ` : '') + e.message);
      console.log(`  [v${version}] ⚠ max rounds atteint, livraison avec erreurs résiduelles`);
      break;
    }
    messages.push({ role: 'user', content: issuesToPrompt(issues) });
  }

  const dt = ((Date.now() - t0) / 1000).toFixed(0);
  console.log(`  [v${version}] terminé en ${dt}s — ${totalSteps} steps, ${totalTokens} tokens`);
  if (lastText) console.log(`  [v${version}] résumé: ${lastText.slice(0, 300)}`);
  console.log(`  [v${version}] → ${outBase}.wav`);

  // --- LOGGING pour dataset / fine-tuning (on ne jette rien) ---
  try {
    const toolCalls = extractToolCalls(messages);
    const durBeats = song.tracks.reduce((mx, t) => Math.max(mx,
      ...t.events.map((e: any) => e.start + (e.dur ?? 1))), 0);
    saveRunLog(outBase, {
      timestamp: new Date().toISOString(),
      brief: opts.brief, variation, model: opts.model,
      system: SYSTEM, messages, toolCalls,
      result: {
        title: song.name, wav: `${outBase}.wav`, songJson: `${outBase}.song.json`,
        durationSec: Math.round(durBeats * 60 / song.tempo),
        tracks: song.tracks.length, validationRounds: rounds,
        validationPassed: passed, residualIssues: residual,
        steps: totalSteps, tokens: totalTokens, wallSec: parseInt(dt),
        finalText: lastText,
      },
      annotation: { rating: null, verdict: '', notes: '' },
    });
    console.log(`  [v${version}] 📝 log sauvegardé (logs/v${version}.log.{json,md})`);
  } catch (e: any) {
    console.error(`  [v${version}] log non sauvé:`, e.message || e);
  }
}

async function main() {
  const opts = parseArgs();
  console.log(`Brief: « ${opts.brief} » | versions: ${opts.n} | modèle: ${opts.model}`);
  // SÉQUENTIEL (jamais parallèle — coût/charge maîtrisés)
  for (let v = 1; v <= opts.n; v++) {
    try { await composeOne(opts, v); }
    catch (e: any) { console.error(`  [v${v}] ERREUR:`, e.message || e); }
  }
  console.log(`\nFini. ${opts.n} version(s) dans ${opts.outDir}/`);
}

main();
