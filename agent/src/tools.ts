/**
 * tools.ts — Les "tools DAW" que l'agent LLM appelle pour composer/éditer.
 *
 * L'agent manipule un objet Song en mémoire (le même format que song.json côté
 * Python). Les tools modifient ce Song, appellent nos règles musicales (via le
 * pont Python music_tools.py), et rendent l'audio (via render_json.py).
 *
 * Philosophie : l'agent est un producteur sur un DAW. Les tools sont les actions
 * du DAW (créer une piste, poser des notes, régler un FX, demander une
 * progression voice-leadée, rendre). Les règles musicales sont disponibles comme
 * outils d'aide — garde-fous appelables, pas imposés.
 */

import { tool } from 'ai';
import { z } from 'zod';
import { execFileSync } from 'node:child_process';
import { writeFileSync, readdirSync } from 'node:fs';
import * as path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..', '..');
const PY = path.join(ROOT, '.venv', 'bin', 'python');

// ---- Types du format Song (miroir de engine/song.py) ----
export interface Note { kind?: 'note'; pitch: number; start: number; dur: number; vel?: number }
export interface Clip {
  kind: 'clip';
  sample: string;        // chemin du fichier .wav (relatif au projet)
  start: number;         // début en beats
  gain: number;          // gain linéaire du clip
  offset: number;        // début de lecture DANS le fichier, en secondes
  length: number | null; // durée à lire en secondes (null = tout le fichier)
  pitch_shift: number;   // transposition en demi-tons (resample)
}
export type Event = Note | Clip;
export interface FX { type: string; params: Record<string, any> }
export interface Automation { target: string; points: [number, number][] }
export interface Track {
  name: string;
  instrument: Record<string, any>;
  events: Event[];
  fx: FX[];
  automation: Automation[];
  gain: number; pan: number; mute: boolean; solo: boolean;
}
export interface Section { name: string; start: number; length: number }
export interface Song {
  name: string; tempo: number; key: string; scale: string;
  time_sig: [number, number];
  tracks: Track[]; sections: Section[]; master_fx: FX[];
}

export function emptySong(): Song {
  return { name: 'untitled', tempo: 90, key: 'C', scale: 'major',
    time_sig: [4, 4], tracks: [], sections: [], master_fx: [] };
}

/** Appel d'un helper musical Python (music_tools.py). */
function pyMusic(fn: string, args: any): any {
  const out = execFileSync(PY, [path.join(ROOT, 'engine', 'music_tools.py'), fn,
    JSON.stringify(args)], { encoding: 'utf-8', maxBuffer: 1 << 24 });
  return JSON.parse(out);
}

/** Construit les tools liés à un Song mutable + un dossier de sortie. */
export function makeTools(song: Song, outBase: string, log: (s: string) => void) {
  const findTrack = (name: string) => song.tracks.find(t => t.name === name);

  return {
    set_song_meta: tool({
      description: 'Définit les métadonnées du morceau (tempo BPM, tonalité, gamme, nom, signature). À appeler en premier.',
      inputSchema: z.object({
        name: z.string().optional(),
        tempo: z.number().describe('BPM, ex 75 lo-fi, 125 house, 142 drill'),
        key: z.string().describe('Tonique: C, Db, D, Eb, E, F, Gb, G, Ab, A, Bb, B'),
        scale: z.string().describe('major, natural_minor, dorian, phrygian, lydian, mixolydian, minor_pentatonic, harmonic_minor...'),
      }),
      execute: async ({ name, tempo, key, scale }) => {
        if (name) song.name = name;
        song.tempo = tempo; song.key = key; song.scale = scale;
        log(`meta: ${song.name} ${tempo}bpm ${key} ${scale}`);
        return { ok: true, tempo, key, scale };
      },
    }),

    add_track: tool({
      description: 'Crée une piste avec un instrument. Instruments: synth {wave:sine|saw|square|triangle,a,d,s,r,cutoff,q,voices,detune,amp}, fm {ratio,index,index_decay,a,d,s,r,amp}, 808 {glide,glide_time,decay,drive,amp}, pluck {decay,amp}, drums {} (la hauteur MIDI choisit la pièce: 36 kick, 38 snare, 39 clap, 42 closed hat, 46 open hat). Pour poser des SAMPLES audio (clips .wav) via add_clip, crée une piste avec instrument {"type":"audioTrack"} (les events seront des clips, pas des notes).',
      inputSchema: z.object({
        name: z.string(),
        instrument: z.record(z.string(), z.any()).describe('dict avec "type" + params, ex {"type":"fm","ratio":2,"index":2.2}. Pour des samples: {"type":"audioTrack"}'),
        gain: z.number().default(0.8),
        pan: z.number().default(0).describe('-1 gauche, 0 centre, +1 droite'),
      }),
      execute: async ({ name, instrument, gain, pan }) => {
        if (findTrack(name)) return { ok: false, error: `piste ${name} existe déjà` };
        song.tracks.push({ name, instrument, events: [], fx: [], automation: [], gain, pan, mute: false, solo: false });
        log(`+track ${name} (${instrument.type})`);
        return { ok: true };
      },
    }),

    list_presets: tool({
      description: 'Liste les instruments PRÊTS À L\'EMPLOI (presets). Catégories : samples_acoustic (vrais instruments échantillonnés = piano, rhodes, violin, viola, cello, contrabass, guitar_acoustic, guitar_electric, bass_electric, organ, harp, vibraphone, glockenspiel, marimba, sax, recorder... — SONNENT RÉALISTES, à privilégier), drumkit (drumkit_808 = vraie TR-808), synth (synthés riches : supersaw_lead, reese_bass, dreamy_pad, warm_epiano, music_box... pour l\'électronique). Appelle ceci AU DÉBUT pour voir ce qui est disponible.',
      inputSchema: z.object({}),
      execute: async () => {
        try { return { ok: true, presets: pyMusic('list_presets', {}) }; }
        catch (e: any) { return { ok: false, error: String(e.message || e) }; }
      },
    }),

    add_track_preset: tool({
      description: 'Crée une piste à partir d\'un PRESET nommé (instrument prêt qui sonne bien). PRÉFÈRE ceci à add_track+instrument brut : les presets samples sonnent réalistes, les synthés sont calibrés anti-criard. Ex: add_track_preset(name="piano", track="keys"). Pour la batterie réaliste: name="drumkit_808".',
      inputSchema: z.object({
        track: z.string().describe('nom de la piste à créer'),
        name: z.string().describe('nom du preset (voir list_presets)'),
        gain: z.number().default(0.8),
        pan: z.number().default(0),
      }),
      execute: async ({ track, name, gain, pan }) => {
        if (findTrack(track)) return { ok: false, error: `piste ${track} existe déjà` };
        let res: any;
        try { res = pyMusic('get_preset', { name }); }
        catch (e: any) { return { ok: false, error: String(e.message || e) }; }
        if (!res.ok) return { ok: false, error: res.error };
        song.tracks.push({ name: track, instrument: res.instrument, events: [],
          fx: [], automation: [], gain, pan, mute: false, solo: false });
        log(`+track ${track} (preset ${name}: ${res.instrument.type})`);
        return { ok: true, instrument_type: res.instrument.type };
      },
    }),

    add_notes: tool({
      description: 'Ajoute des notes à une piste. start et dur en BEATS (noires). pitch en MIDI (C4=60, A4=69). vel 0..1. Pour les drums, pitch sélectionne la pièce.',
      inputSchema: z.object({
        track: z.string(),
        notes: z.array(z.object({
          pitch: z.number(), start: z.number(), dur: z.number(),
          vel: z.number().min(0).max(1).default(0.8),
        })),
      }),
      execute: async ({ track, notes }) => {
        const t = findTrack(track);
        if (!t) return { ok: false, error: `piste ${track} introuvable` };
        for (const n of notes) t.events.push({ pitch: n.pitch, start: n.start, dur: n.dur, vel: n.vel ?? 0.8 });
        log(`+${notes.length} notes -> ${track}`);
        return { ok: true, total: t.events.length };
      },
    }),

    replace_notes: tool({
      description: 'REMPLACE toutes les notes d\'une piste (efface les anciennes, pose les nouvelles). Utile pour corriger une mélodie/basse mal placée sans cumuler.',
      inputSchema: z.object({
        track: z.string(),
        notes: z.array(z.object({
          pitch: z.number(), start: z.number(), dur: z.number(),
          vel: z.number().min(0).max(1).default(0.8),
        })),
      }),
      execute: async ({ track, notes }) => {
        const t = findTrack(track);
        if (!t) return { ok: false, error: `piste ${track} introuvable` };
        t.events = notes.map(n => ({ pitch: n.pitch, start: n.start, dur: n.dur, vel: n.vel ?? 0.8 }));
        log(`replace ${track}: ${notes.length} notes`);
        return { ok: true, total: t.events.length };
      },
    }),

    add_fx: tool({
      description: 'Ajoute un effet à une piste (ou au master si track="master"). FX disponibles: eq {highpass,lowpass,lowshelf_db,lowshelf_hz,highshelf_db,highshelf_hz}, reverb {decay,mix,pre_delay,damp}, delay {time_beats,feedback,mix,pingpong}, compressor {threshold_db,ratio,attack,release,makeup_db}, saturate {drive,mix}, bitcrush {bits,downsample}. FX DE MOUVEMENT/DIMENSION (ajoutent profondeur et largeur): chorus {rate,depth,mix,voices,stereo} (épaissit, élargit — top sur pads/guitares/rhodes), phaser {rate,depth,stages,feedback,mix} (balayage, mouvement psyché), flanger {rate,depth,feedback,mix} (effet jet), tremolo {rate,depth} (amplitude pulsée), autopan {rate,depth} (déplace L/R). Utilise chorus/reverb pour la profondeur, phaser/flanger pour le mouvement.',
      inputSchema: z.object({
        track: z.string().describe('nom de piste ou "master"'),
        type: z.string(),
        params: z.record(z.string(), z.any()).default({}),
      }),
      execute: async ({ track, type, params }) => {
        if (track === 'master') { song.master_fx.push({ type, params }); log(`+fx master ${type}`); return { ok: true }; }
        const t = findTrack(track);
        if (!t) return { ok: false, error: `piste ${track} introuvable` };
        t.fx.push({ type, params });
        log(`+fx ${track} ${type}`);
        return { ok: true };
      },
    }),

    add_section: tool({
      description: 'Marque une section structurelle (intro/verse/chorus/build/drop/bridge/outro...) à un beat donné, pour documenter la forme.',
      inputSchema: z.object({ name: z.string(), start: z.number(), length: z.number() }),
      execute: async ({ name, start, length }) => {
        song.sections.push({ name, start, length });
        return { ok: true };
      },
    }),

    // --- Aides musicales (nos règles validées) ---
    get_progression: tool({
      description: 'Calcule une progression d\'accords VOICE-LEADÉE (voix qui bougent peu = sonne fluide, OBLIGATOIRE pour de bons accords). Donne le chiffrage romain, reçois les notes MIDI par mesure. Utilise ces notes pour add_notes sur la piste d\'accords.',
      inputSchema: z.object({
        key: z.string(), scale: z.string(),
        romans: z.array(z.string()).describe('ex ["I","vi","ii","V"] ou ["i","VI","III","VII"]'),
        center: z.number().default(64).describe('centre du voicing en MIDI (64=E4)'),
      }),
      execute: async ({ key, scale, romans, center }) => {
        try { return { ok: true, ...pyMusic('progression_voiced', { key, scale, romans, center }) }; }
        catch (e: any) { return { ok: false, error: String(e.message || e) }; }
      },
    }),

    get_melody: tool({
      description: 'Génère une phrase mélodique DIRIGÉE (contour + ancrage harmonique + notes étrangères expressives qui font "chanter"). Retourne des notes {pitch,start,DUR} PRÊTES (durées déjà calculées) — pose-les directement via add_notes. IMPORTANT tempo : pour un morceau LENT/ambient (< 80 BPM), mets legato=true et une grille espacée (ex [0,2] ou [0,1.5,3]) → notes longues tenues, pas de croches rapides (sinon le MIDI sonne "bizarre"/haché). Pour un tempo medium/rapide, garde la grille par défaut.',
      inputSchema: z.object({
        key: z.string(), scale: z.string(),
        voicings: z.array(z.array(z.number())).describe('accords MIDI, 1 par mesure'),
        contour: z.enum(['arch', 'inv_arch', 'ascending', 'descending', 'wave']).default('arch'),
        octave_offset: z.number().default(12),
        range_degrees: z.number().default(7),
        rest_prob: z.number().default(0.2),
        climax_beat: z.number().optional().describe('beat où poser une appoggiature expressive'),
        grid: z.array(z.number()).optional().describe('positions rythmiques (beats) où des notes PEUVENT tomber, dans une mesure. Défaut [0,0.5,1,2,2.5,3]. Pour lent/ambient: espacer, ex [0,2] ou [0,1.5,3].'),
        legato: z.boolean().default(false).describe('true = notes longues tenues (ambient/lent). false = respiration normale.'),
        max_dur: z.number().optional().describe('durée max d\'une note en beats (auto si absent)'),
        bpbar: z.number().default(4),
        seed: z.number().default(7),
      }),
      execute: async (args) => {
        try { return { ok: true, ...pyMusic('melody_phrase', args) }; }
        catch (e: any) { return { ok: false, error: String(e.message || e) }; }
      },
    }),

    check_mix: tool({
      description: 'Vérifie la cohérence musicale d\'une piste mélodique AVANT de rendre : proportion de notes ancrées sur les temps forts (devrait être majoritaire pour la mélodie/basse), notes hors-grille, chevauchements. Appelle-le sur la mélodie et la basse pour détecter un "décalage" qui sonnerait bizarre.',
      inputSchema: z.object({ track: z.string() }),
      execute: async ({ track }) => {
        const t = findTrack(track);
        if (!t) return { ok: false, error: `piste ${track} introuvable` };
        const ev = t.events.filter((e): e is Note => e.kind !== 'clip');
        if (!ev.length) return { ok: true, note: 'piste vide (ou sans notes)' };
        const onStrong = ev.filter(n => Math.abs(n.start - Math.round(n.start)) < 1e-6).length;
        const onBeatGrid = ev.filter(n => Math.abs(n.start * 4 - Math.round(n.start * 4)) < 1e-6).length;
        const strongPct = Math.round(100 * onStrong / ev.length);
        const sorted = [...ev].sort((a, b) => a.start - b.start);
        let overlaps = 0;
        for (let i = 0; i < sorted.length - 1; i++)
          if (sorted[i].start + sorted[i].dur > sorted[i + 1].start + 0.01) overlaps++;
        const warnings: string[] = [];
        if (strongPct < 40) warnings.push(
          `SEULEMENT ${strongPct}% des notes tombent sur un temps fort (entier). ` +
          `Une mélodie/basse trop syncopée "flotte" et se désynchronise de l'harmonie. ` +
          `Vise plus de notes sur les beats 0,1,2,3 de chaque mesure (surtout les notes longues/accentuées), garde les contretemps pour les notes de passage courtes.`);
        if (overlaps > ev.length * 0.2) warnings.push(`${overlaps} chevauchements (notes qui débordent les unes sur les autres).`);
        return { ok: true, strongBeatPct: strongPct, onGridPct: Math.round(100 * onBeatGrid / ev.length), overlaps, warnings };
      },
    }),

    // --- Édition fine du son (après coup) ---
    set_instrument_param: tool({
      description: 'Modifie un ou plusieurs paramètres de l\'instrument d\'une piste existante (merge dans instrument). Permet d\'affiner un son après coup sans recréer la piste : ex changer cutoff/q/wave d\'un synth, index/ratio d\'un fm, decay/drive d\'un 808. Le "type" peut être changé aussi mais évite-le sauf besoin. Un param inconnu de l\'instrument est ignoré au rendu.',
      inputSchema: z.object({
        track: z.string(),
        params: z.record(z.string(), z.any()).describe('params à merger, ex {"cutoff":1800,"q":1.4} ou {"index":3.5}'),
      }),
      execute: async ({ track, params }) => {
        const t = findTrack(track);
        if (!t) return { ok: false, error: `piste ${track} introuvable` };
        Object.assign(t.instrument, params);
        log(`instrument ${track}: ${Object.keys(params).join(',')}`);
        return { ok: true, instrument: t.instrument };
      },
    }),

    set_track_mix: tool({
      description: 'Règle le mix d\'une piste : gain (0..1.5, 1=neutre), pan (-1 gauche .. +1 droite), mute, solo. Tous les champs sont optionnels — ne passe que ce que tu veux changer. Rappel: si une piste est en solo, seules les pistes solo sonnent.',
      inputSchema: z.object({
        track: z.string(),
        gain: z.number().min(0).max(1.5).optional(),
        pan: z.number().min(-1).max(1).optional(),
        mute: z.boolean().optional(),
        solo: z.boolean().optional(),
      }),
      execute: async ({ track, gain, pan, mute, solo }) => {
        const t = findTrack(track);
        if (!t) return { ok: false, error: `piste ${track} introuvable` };
        if (gain !== undefined) t.gain = gain;
        if (pan !== undefined) t.pan = pan;
        if (mute !== undefined) t.mute = mute;
        if (solo !== undefined) t.solo = solo;
        log(`mix ${track}: gain=${t.gain} pan=${t.pan} mute=${t.mute} solo=${t.solo}`);
        return { ok: true, gain: t.gain, pan: t.pan, mute: t.mute, solo: t.solo };
      },
    }),

    set_fx_param: tool({
      description: 'Modifie les params d\'un FX déjà présent sur une piste (ou "master"). Cible le FX par son type (fx_type, 1er FX de ce type) OU par son index (fx_index, position dans la chaîne). Merge les params dans ce FX. Ex resserrer un filtre, baisser le mix d\'une reverb après coup.',
      inputSchema: z.object({
        track: z.string().describe('nom de piste ou "master"'),
        fx_type: z.string().optional().describe('cible le 1er FX de ce type, ex "reverb"'),
        fx_index: z.number().int().optional().describe('cible le FX à cet index dans la chaîne (0-based)'),
        params: z.record(z.string(), z.any()),
      }),
      execute: async ({ track, fx_type, fx_index, params }) => {
        const chain = track === 'master' ? song.master_fx : findTrack(track)?.fx;
        if (!chain) return { ok: false, error: `piste ${track} introuvable` };
        let fx: FX | undefined;
        if (fx_index !== undefined) fx = chain[fx_index];
        else if (fx_type !== undefined) fx = chain.find(f => f.type === fx_type);
        else return { ok: false, error: 'fournis fx_type ou fx_index' };
        if (!fx) return { ok: false, error: `FX introuvable (${fx_type ?? fx_index}) sur ${track}` };
        Object.assign(fx.params, params);
        log(`fx ${track} ${fx.type}: ${Object.keys(params).join(',')}`);
        return { ok: true, fx };
      },
    }),

    remove_track: tool({
      description: 'Supprime une piste par son nom (avec ses notes, FX, automation). Irréversible.',
      inputSchema: z.object({ track: z.string() }),
      execute: async ({ track }) => {
        const i = song.tracks.findIndex(t => t.name === track);
        if (i < 0) return { ok: false, error: `piste ${track} introuvable` };
        song.tracks.splice(i, 1);
        log(`-track ${track}`);
        return { ok: true, remaining: song.tracks.length };
      },
    }),

    remove_fx: tool({
      description: 'Retire un FX d\'une piste (ou "master"). Par type (fx_type, retire le 1er de ce type) OU par index (fx_index).',
      inputSchema: z.object({
        track: z.string().describe('nom de piste ou "master"'),
        fx_type: z.string().optional(),
        fx_index: z.number().int().optional(),
      }),
      execute: async ({ track, fx_type, fx_index }) => {
        const chain = track === 'master' ? song.master_fx : findTrack(track)?.fx;
        if (!chain) return { ok: false, error: `piste ${track} introuvable` };
        let idx = -1;
        if (fx_index !== undefined) idx = fx_index;
        else if (fx_type !== undefined) idx = chain.findIndex(f => f.type === fx_type);
        else return { ok: false, error: 'fournis fx_type ou fx_index' };
        if (idx < 0 || idx >= chain.length) return { ok: false, error: `FX introuvable (${fx_type ?? fx_index}) sur ${track}` };
        const [removed] = chain.splice(idx, 1);
        log(`-fx ${track} ${removed.type}`);
        return { ok: true, removed: removed.type };
      },
    }),

    add_automation: tool({
      description: 'Ajoute une courbe d\'automation à une piste : un paramètre qui varie dans le temps, interpolé linéairement entre les points. C\'est ce qui permet les FILTER SWEEPS et les FADES.\n- target "cutoff" : balaye la fréquence de coupure du filtre, valeur en Hz (ex sweep 400->6000 sur un build pour ouvrir le son vers le drop).\n- target "gain" : multiplie l\'amplitude de la piste (ex fade in 0->1, fade out 1->0).\npoints = liste de [beat, valeur]. Les beats doivent être croissants.',
      inputSchema: z.object({
        track: z.string(),
        target: z.enum(['cutoff', 'gain']).describe('cutoff = Hz (filter sweep), gain = multiplicateur d\'ampli (fade)'),
        points: z.array(z.object({
          beat: z.number().describe('position en beats'),
          value: z.number().describe('valeur (Hz pour cutoff, multiplicateur pour gain)'),
        })).min(2).describe('points de la courbe, beats croissants, ex [{beat:0,value:400},{beat:8,value:6000}]'),
      }),
      execute: async ({ track, target, points }) => {
        const t = findTrack(track);
        if (!t) return { ok: false, error: `piste ${track} introuvable` };
        const pts = points.map(p => [p.beat, p.value] as [number, number]);
        t.automation.push({ target, points: pts });
        log(`+automation ${track} ${target} (${points.length} pts)`);
        return { ok: true, total: t.automation.length };
      },
    }),

    // --- Samples / clips audio ---
    list_samples: tool({
      description: 'Liste les fichiers .wav disponibles dans le dossier samples/ du projet (à utiliser avec add_clip). Si le dossier n\'existe pas encore, retourne une liste vide avec une note.',
      inputSchema: z.object({}),
      execute: async () => {
        const dir = path.join(ROOT, 'samples');
        try {
          const files = readdirSync(dir).filter(f => f.toLowerCase().endsWith('.wav'));
          return { ok: true, dir, samples: files };
        } catch {
          return { ok: true, dir, samples: [], note: 'dossier samples/ inexistant — aucun sample disponible' };
        }
      },
    }),

    add_clip: tool({
      description: 'Pose un sample audio (clip .wav) sur une piste de type audioTrack (crée d\'abord la piste via add_track avec instrument {"type":"audioTrack"}). Utilise list_samples pour connaître les fichiers dispo. start en BEATS. pitch_shift en demi-tons (resample, change aussi la durée comme un vinyle). gain linéaire (1=neutre).',
      inputSchema: z.object({
        track: z.string(),
        sample: z.string().describe('nom de fichier dans samples/, ex "vox.wav"'),
        start: z.number().describe('début en beats'),
        gain: z.number().default(1.0),
        pitch_shift: z.number().default(0).describe('transposition en demi-tons'),
      }),
      execute: async ({ track, sample, start, gain, pitch_shift }) => {
        const t = findTrack(track);
        if (!t) return { ok: false, error: `piste ${track} introuvable` };
        const samplePath = path.posix.join('samples', sample);
        t.events.push({ kind: 'clip', sample: samplePath, start, gain, offset: 0, length: null, pitch_shift });
        log(`+clip ${sample} -> ${track} @${start}`);
        return { ok: true, total: t.events.length };
      },
    }),

    render: tool({
      description: 'Rend le morceau actuel en WAV. À appeler quand la composition est prête (ou pour vérifier). Retourne la durée et le chemin. Tu ne peux pas écouter — c\'est l\'humain qui jugera.',
      inputSchema: z.object({}),
      execute: async () => {
        const jsonPath = `${outBase}.song.json`;
        const wavPath = `${outBase}.wav`;
        writeFileSync(jsonPath, JSON.stringify(songToPy(song), null, 2));
        try {
          const out = execFileSync(PY, [path.join(ROOT, 'engine', 'render_json.py'), jsonPath, wavPath],
            { encoding: 'utf-8', maxBuffer: 1 << 24 });
          log(`render: ${out.trim()}`);
          return { ok: true, result: out.trim(), wav: wavPath, json: jsonPath };
        } catch (e: any) {
          return { ok: false, error: String(e.stderr || e.message || e) };
        }
      },
    }),
  };
}

/** Sérialise le Song au format attendu par song.py (events avec kind). */
export function songToPy(song: Song): any {
  return {
    name: song.name, tempo: song.tempo, key: song.key, scale: song.scale,
    time_sig: song.time_sig,
    tracks: song.tracks.map(t => ({
      name: t.name, instrument: t.instrument,
      events: t.events.map(e =>
        e.kind === 'clip'
          ? { kind: 'clip', sample: e.sample, start: e.start, gain: e.gain ?? 1.0,
              offset: e.offset ?? 0, length: e.length ?? null, pitch_shift: e.pitch_shift ?? 0 }
          : { kind: 'note', pitch: e.pitch, start: e.start, dur: e.dur, vel: e.vel ?? 0.8 }),
      fx: t.fx.map(f => ({ type: f.type, params: f.params })),
      automation: (t.automation ?? []).map(a => ({ target: a.target, points: a.points })),
      gain: t.gain, pan: t.pan, mute: t.mute, solo: t.solo,
    })),
    sections: song.sections.map(s => ({ name: s.name, start: s.start, length: s.length })),
    master_fx: song.master_fx.map(f => ({ type: f.type, params: f.params })),
  };
}
