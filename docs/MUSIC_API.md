# MUSIC_API — Référence de composition pour l'agent

> **But.** Ce document est LE contexte de référence pour composer/éditer de la musique
> dans `music-by-code`. Tu manipules un **arbre d'objets JSON** (`song.json`) rendu en WAV
> par un moteur Python. Toute valeur, tout nom de paramètre et toute plage ci-dessous sont
> tirés **directement du code source** (`engine/`, `lib/`, `knowledge/`). Respecte-les à la
> lettre : un mauvais nom de param ou une valeur hors plage produit du faux ou est ignorée.

---

## 0. Règles d'or (à ne jamais violer)

1. **Le temps est en BEATS (noires), pas en secondes.** Conversion : `secondes = beats * 60 / tempo`.
   En 4/4 : 1 mesure = 4 beats ; une croche = 0.5 beat ; une double-croche = 0.25 beat.
2. **Les hauteurs sont en MIDI.** `C4 = 60`, `A4 = 69 = 440 Hz`. Formule : `freq = 440 * 2^((midi-69)/12)`.
3. **Vélocité ∈ [0, 1]** (0.8 par défaut). Pour les batteries, la vélocité = volume du coup.
4. **Sur les drums, la hauteur MIDI choisit la pièce** : `36`=kick, `38`=snare, `39`=clap,
   `42`=closed hat, `46`=open hat. Toute autre valeur → kick par défaut.
5. **Voice leading obligatoire** dès qu'on enchaîne des accords (sinon ça sonne « faux »).
   Utiliser `lead_voicings` / `closest_voicing`, jamais `chord()` empilé brut en boucle.
6. Un paramètre **inconnu d'un instrument/FX est silencieusement ignoré** (le code lit avec
   `.get(nom, défaut)`). Donc : pas de typo, vérifie les noms exacts ci-dessous.

---

## 1. Format du projet (`song.json`)

Structure de l'arbre :

```
Song (tempo, key, scale, time_sig, name)
 ├── tracks[]            (pistes)
 │    ├── instrument {}  (type + params, ex {"type":"synth","wave":"saw"})
 │    ├── events[]       (Note OU Clip)
 │    ├── fx[]           (chaîne d'effets en série)
 │    ├── automation[]   (courbes de paramètres dans le temps)
 │    └── gain / pan / mute / solo
 ├── sections[]          (intro, couplet… repérées en beats)
 └── master_fx[]         (FX appliqués au mix final)
```

### 1.1 Song

| Champ | Type | Défaut | Rôle |
|---|---|---|---|
| `name` | string | `"untitled"` | nom du morceau |
| `tempo` | float | `120.0` | BPM (noires/minute) |
| `key` | string | `"C"` | tonique (purement informatif au rendu : n'affecte pas les hauteurs MIDI) |
| `scale` | string | `"major"` | nom de gamme (informatif au rendu ; les hauteurs réelles viennent des Notes) |
| `time_sig` | `[int,int]` | `[4,4]` | signature ; `beats_per_bar = num * 4/den` |
| `tracks` | `Track[]` | `[]` | les pistes |
| `sections` | `Section[]` | `[]` | structure |
| `master_fx` | `FX[]` | `[]` | effets du bus master |

⚠️ `key`/`scale`/`time_sig` ne **transposent pas** et ne **contraignent pas** les notes au
rendu — ce sont des métadonnées de contexte. C'est à toi (au moment de générer les `Note`)
de produire des hauteurs MIDI cohérentes avec la tonalité. Utilise `lib/theory.py` pour ça.

JSON sérialisé exact d'un Song :
```json
{
  "name": "...", "tempo": 120.0, "key": "C", "scale": "major", "time_sig": [4, 4],
  "tracks": [ ... ], "sections": [ ... ], "master_fx": [ ... ]
}
```

### 1.2 Track

| Champ | Type | Défaut | Rôle |
|---|---|---|---|
| `name` | string | — | nom de piste |
| `instrument` | dict | `{"type":"synth"}` | instrument + params (voir §2) |
| `events` | `(Note\|Clip)[]` | `[]` | notes symboliques ou clips audio |
| `fx` | `FX[]` | `[]` | chaîne d'effets, appliquée **en série** |
| `automation` | `Automation[]` | `[]` | courbes de paramètres |
| `gain` | float | `1.0` | gain linéaire de la piste (1.0 = neutre) |
| `pan` | float | `0.0` | -1 = gauche, +1 = droite |
| `mute` | bool | `false` | piste muette |
| `solo` | bool | `false` | si une piste est en solo, seules les pistes solo sonnent |

JSON sérialisé :
```json
{
  "name": "lead", "instrument": {"type": "synth", "wave": "saw"},
  "events": [ ... ], "fx": [ ... ], "automation": [ ... ],
  "gain": 1.0, "pan": 0.0, "mute": false, "solo": false
}
```

### 1.3 Note (event `kind: "note"`)

| Champ | Type | Défaut | Plage | Rôle |
|---|---|---|---|---|
| `pitch` | int | — | 0..127 | hauteur MIDI (60 = C4). Sur drums : sélectionne la pièce. |
| `start` | float | — | ≥ 0 | début en **beats** |
| `dur` | float | — | > 0 | durée en **beats** |
| `vel` | float | `0.8` | 0..1 | vélocité / intensité |

```json
{"kind": "note", "pitch": 60, "start": 0.0, "dur": 1.0, "vel": 0.8}
```

### 1.4 Clip (event `kind: "clip"`) — extrait audio (.wav)

| Champ | Type | Défaut | Rôle |
|---|---|---|---|
| `sample` | string | — | chemin du fichier audio (relatif au projet) |
| `start` | float | — | début en **beats** |
| `gain` | float | `1.0` | gain linéaire du clip |
| `offset` | float | `0.0` | début de lecture **dans le fichier**, en **secondes** |
| `length` | float \| null | `null` | durée à lire en **secondes** (`null` = tout le fichier) |
| `pitch_shift` | float | `0.0` | transposition en **demi-tons** (resample, change aussi la durée comme un vinyle) |

```json
{"kind": "clip", "sample": "samples/vox.wav", "start": 8.0,
 "gain": 1.0, "offset": 0.5, "length": 4.0, "pitch_shift": -2.0}
```

### 1.5 FX

```json
{"type": "reverb", "params": {"decay": 1.2, "mix": 0.25}}
```
`type` choisit l'algo (voir §3), `params` le règle. Tout param absent prend son défaut.

### 1.6 Automation

```json
{"target": "instrument.cutoff", "points": [[0.0, 400], [8.0, 4000]]}
```
- `target` : ce qui est automatisé (ex `"instrument.cutoff"`, `"gain"`).
- `points` : liste de `[beat, valeur]`, **interpolée linéairement** au rendu.

### 1.7 Section

```json
{"name": "intro", "start": 0.0, "length": 16.0}
```
`start` et `length` en **beats**. Sert à structurer/dimensionner ; n'altère pas les notes.

---

## 2. Instruments (`engine/instruments.py`)

Un instrument est un dict `{"type": "...", ...params}`. Types disponibles :
`synth`, `fm`, `808`, `pluck`, `drums`. Un type inconnu retombe sur `synth`.

### 2.1 `synth` — synthé soustractif (le couteau suisse : leads, basses, pads, accords)

| Param | Type | Défaut | Plage utile | Rôle |
|---|---|---|---|---|
| `wave` | string | `"saw"` | `sine\|saw\|square\|triangle` | forme d'onde (timbre de base) |
| `a` | float (s) | `0.01` | 0.001–2.0 | attaque |
| `d` | float (s) | `0.12` | 0.02–2.0 | décroissance |
| `s` | float | `0.7` | 0–1 | niveau de sustain |
| `r` | float (s) | `0.2` | 0.02–4.0 | release |
| `cutoff` | float (Hz) | `None` | 200–8000 | fréquence de coupure passe-bas. `None`/absent = pas de filtre |
| `q` | float | `0.7` | 0.5–4.0 | résonance. **>0.71 → filtre résonant** ; ≤0.71 → passe-bas doux |
| `voices` | int | `1` | 1–7 | unisson (épaissit le son). Effectif **seulement si `detune`>0** |
| `detune` | float (cents) | `0.0` | 5–30 | écart max entre voix (largeur de l'unisson) |
| `amp` | float | `0.7` | 0–1 | amplitude |

Notes : `sine`/`triangle` = doux ; `saw` = riche (basses, pads, leads) ; `square` = creux/nasal
(leads chiptune). Pour un **pad large** : `voices: 5, detune: 22, a/r` longs, `cutoff` modéré.

### 2.2 `fm` — synthèse FM 2 opérateurs (cloches, e-pianos, basses métalliques)

| Param | Type | Défaut | Plage utile | Rôle |
|---|---|---|---|---|
| `ratio` | float | `2.0` | 0.5–8 | f_modulatrice / f_porteuse. Entiers → harmonique ; non-entiers → cloche/inharmonique |
| `index` | float | `3.0` | 1–8 | profondeur de modulation (brillance/richesse) |
| `index_decay` | float | `2.0` | 0–5 | décroissance de l'index (cloche : l'attaque brille puis s'adoucit) |
| `a` | float (s) | `0.005` | 0.001–0.1 | attaque |
| `d` | float (s) | `0.3` | 0.05–2 | décroissance |
| `s` | float | `0.4` | 0–1 | sustain |
| `r` | float (s) | `0.3` | 0.05–4 | release |
| `amp` | float | `0.7` | 0–1 | amplitude |

E-piano : `ratio: 1.0, index: 2–3`. Cloche : `ratio: 3.01/3.5, index: 4, index_decay: 3`.

### 2.3 `808` — sub-bass glissé (trap/drill, longue traîne)

| Param | Type | Défaut | Plage utile | Rôle |
|---|---|---|---|---|
| `glide` | float (demi-tons) | `0.0` | 0–12 | hauteur de départ **au-dessus** de la cible (portamento descendant). 0 = note posée |
| `glide_time` | float (s) | `0.06` | 0.03–0.12 | durée du glissando |
| `decay` | float | `1.4` | 0.8–2.5 | forme de l'extinction (plus haut = plus court) |
| `drive` | float | `1.5` | 1–3 | saturation (tanh) — corps/agressivité |
| `click` | float | `0.15` | 0–0.3 | transitoire d'attaque (claque) |
| `tail` | float (s) | `0.3` | 0.1–0.6 | traîne ajoutée après `dur` |
| `amp` | float | `0.9` | 0–1 | amplitude |

Musicalement : pose le 808 sur la **fondamentale de l'accord**, registre très grave
(MIDI ~24–36). `glide` imite le slide trap/drill entre deux notes.

### 2.4 `pluck` — corde pincée (Karplus-Strong) (guitare/harpe, son naturel)

| Param | Type | Défaut | Plage utile | Rôle |
|---|---|---|---|---|
| `decay` | float | `0.996` | 0.985–0.999 | facteur de décroissance de la boucle (plus haut = sonne plus longtemps) |
| `amp` | float | `0.8` | 0–1 | amplitude |

### 2.5 `drums` — kit de batterie (la hauteur MIDI choisit la pièce)

`{"type": "drums", ...params}`. La pièce jouée dépend du `pitch` de la Note :

| MIDI | Pièce | Note GM |
|---|---|---|
| `36` | kick | C1 |
| `38` | snare | D1 |
| `39` | clap | D#1 |
| `42` | closed hat | F#1 |
| `46` | open hat | A#1 (decay plus long auto) |

Params (passés dans le dict instrument, lus selon la pièce) :

**Kick** (pitch 36) :
| Param | Défaut | Plage | Rôle |
|---|---|---|---|
| `f0` | `120.0` Hz | 80–200 | fréquence de départ du pitch-drop |
| `f1` | `45.0` Hz | 35–60 | fréquence finale (corps grave) |
| `pitch_decay` | `0.03` s | 0.01–0.08 | vitesse du pitch-drop |
| `amp_decay` | `6.0` | 4–12 | décroissance d'amplitude (plus haut = plus court/punchy) |
| `click` | `0.0` | 0–0.3 | claque d'attaque |

**Snare** (pitch 38) :
| Param | Défaut | Plage | Rôle |
|---|---|---|---|
| `tone` | `190.0` Hz | 150–250 | hauteur du corps tonal |
| `tone_decay` | `12.0` | 8–20 | décroissance du corps |
| `noise_decay` | `18.0` | 12–30 | décroissance du bruit |
| `noise_mix` | `0.7` | 0–1 | part de bruit vs corps (1 = très « ts ») |

**Hat** (pitch 42/46) :
| Param | Défaut | Plage | Rôle |
|---|---|---|---|
| `decay` | `40.0` (closed) / `8.0` (open, auto) | 5–60 | décroissance (bas = open/long) |
| `hp` | `7000` Hz | 5000–9000 | coupe-bas (brillance) |

**Clap** (pitch 39) : pas de param exposé (enveloppe et bandes fixes).

⚠️ Les params drums **s'appliquent à toutes les pièces du kit en même temps** (ils sont
sur le dict instrument de la piste). En pratique, chaque pièce ne lit que les clés qui la
concernent ; les clés `kick`/`snare`/`hat` imbriquées **ne sont PAS** un format reconnu par
le moteur — voir l'ambiguïté signalée en fin de document.

### 2.6 Sampler / Clips

Les `Clip` lisent un `.wav` mono (les stéréo sont moyennés), resamplé au SR du moteur.
`pitch_shift` transpose par resample (modifie la durée). Pas d'instrument dédié : un Clip
se pose directement dans `events`.

---

## 3. Effets (`engine/fx.py`)

Chaîne appliquée **en série** dans l'ordre du tableau `fx`. Types : `eq`, `reverb`, `delay`,
`compressor`, `saturate`, `bitcrush`. Un `type` inconnu est ignoré.

### 3.1 `eq`
| Param | Type | Défaut | Rôle |
|---|---|---|---|
| `highpass` | Hz | absent | coupe-bas (nettoyer le grave) |
| `lowpass` | Hz | absent | coupe-haut (adoucir l'aigu) |
| `lowshelf_db` | dB | absent | gain shelf basse (négatif = couper le bas) |
| `lowshelf_hz` | Hz | absent | fréquence du shelf bas (**requis avec `lowshelf_db`**) |
| `highshelf_db` | dB | absent | gain shelf aigu |
| `highshelf_hz` | Hz | absent | fréquence du shelf aigu (**requis avec `highshelf_db`**) |

⚠️ Un shelf n'agit que si **les deux clés** (`_db` ET `_hz`) sont présentes et non nulles.

### 3.2 `reverb`
| Param | Défaut | Plage | Rôle |
|---|---|---|---|
| `decay` | `1.2` s | 0.3–4.0 | longueur de la queue |
| `mix` | `0.25` | 0–1 | dose wet/dry |
| `pre_delay` | `0.02` s | 0–0.1 | délai avant la réverb |
| `damp` | `6000` Hz | 3000–9000 | amortissement de l'aigu (bas = sombre/feutré) |

Subtile : `decay: 0.8, mix: 0.15`. Grande salle : `decay: 2.5, mix: 0.35, damp: 5000`.

### 3.3 `delay` (synchronisé au tempo)
| Param | Défaut | Plage | Rôle |
|---|---|---|---|
| `time_beats` | `0.5` | 0.25–1.0 | délai en **beats** (0.75 = croche pointée, 0.5 = croche) |
| `feedback` | `0.35` | 0–0.7 | nombre de répétitions (>0.7 part en boucle) |
| `mix` | `0.25` | 0–1 | dose wet |

(`pingpong` mentionné dans la docstring mais **non implémenté** dans le code actuel.)

### 3.4 `compressor`
| Param | Défaut | Plage | Rôle |
|---|---|---|---|
| `threshold_db` | `-18` | -40..0 | seuil de compression |
| `ratio` | `3.0` | 1.5–10 | taux (4 = ferme, 8+ = limiteur) |
| `attack` | `0.005` s | 0.001–0.05 | attaque |
| `release` | `0.08` s | 0.03–0.3 | release |
| `makeup_db` | `0` | 0–12 | gain de compensation |

### 3.5 `saturate`
| Param | Défaut | Plage | Rôle |
|---|---|---|---|
| `drive` | `2.0` | 1–6 | chaleur / distorsion harmonique (tanh) |
| `mix` | `1.0` | 0–1 | dose wet |

### 3.6 `bitcrush` (lo-fi)
| Param | Défaut | Plage | Rôle |
|---|---|---|---|
| `bits` | `10` | 4–12 | réduction de résolution (bas = sale) |
| `downsample` | `1` | 1–8 | decimation (>1 = aliasing lo-fi) |

---

## 4. Théorie musicale (`lib/theory.py`)

Tout en demi-tons / MIDI. `C4 = 60`, `A4 = 69 = 440 Hz`.

### 4.1 Gammes — `SCALES` (noms EXACTS disponibles)

`major` (= `ionian`), `natural_minor` (= `aeolian`), `dorian`, `phrygian`, `lydian`,
`mixolydian`, `locrian`, `minor_pentatonic`, `major_pentatonic`, `blues`, `whole_tone`,
`harmonic_minor`, `melodic_minor`, `chromatic`.

Intervalles clés :
- `major` `[0,2,4,5,7,9,11]` · `natural_minor` `[0,2,3,5,7,8,10]`
- `dorian` `[0,2,3,5,7,9,10]` · `phrygian` `[0,1,3,5,7,8,10]` · `mixolydian` `[0,2,4,5,7,9,10]`
- `minor_pentatonic` `[0,3,5,7,10]` · `blues` `[0,3,5,6,7,10]`

### 4.2 Accords — `CHORDS` (qualités EXACTES)

`maj`, `min`, `dim`, `aug`, `sus2`, `sus4`, `maj7`, `min7`, `dom7`, `dim7`, `m7b5`,
`min9`, `maj9`, `add9`, `6`, `min6`.

### 4.3 Fonctions

- `scale(root_midi, name="major", octaves=1) -> List[int]` : notes MIDI de la gamme
  (tonique du haut incluse).
- `chord(root_midi, quality="maj") -> List[int]` : notes MIDI d'un accord.
- `diatonic_chord(root_midi, degree, key="major", sevenths=False) -> List[int]` :
  accord diatonique du degré (1–7), qualité correcte pour majeur/mineur naturel.
- `progression(root_midi, romans, key="major", sevenths=False) -> List[List[int]]` :
  convertit `["I","V","vi","IV"]` en liste d'accords MIDI. **La casse du chiffrage est
  ignorée** : la qualité vient du degré diatonique (pour forcer une qualité, utiliser
  `chord()`). Romains acceptés : `i..vii` (suffixes `°`/`+`/chiffres tolérés et ignorés).

Diatoniques de référence (majeur) : I=maj, ii=min, iii=min, IV=maj, V=maj, vi=min, vii=dim.
Mineur naturel : i=min, ii=dim, III=maj, iv=min, v=min, VI=maj, VII=maj.

---

## 5. Voice leading (`knowledge/voicing.py`)

**Toujours** voice-leader une suite d'accords (cf. règle d'or 5). Registre par défaut
`low=55 (G3) … high=76 (E5)`.

- `initial_voicing(pcs, center=64) -> List[int]` : voicing de départ serré autour de
  `center` (≈ E4). `pcs` = notes MIDI ou classes de hauteur d'un accord.
- `lead_voicings(chords_pcs, first_voicing, low=55, high=76) -> List[List[int]]` :
  voice-leade une suite d'accords à partir d'un premier voicing donné ; chaque accord
  suivant est placé au plus proche du précédent (notes communes gardées).
- `closest_voicing(pcs, prev, low=55, high=76) -> List[int]` : un seul accord, placé au
  plus proche de `prev`.

**Recette type** : `prog = progression(...)` → `v0 = initial_voicing(prog[0])` →
`voicings = lead_voicings(prog, v0)`. Puis poser chaque voicing comme un paquet de Notes.

---

## 6. Mélodie dirigée (`knowledge/melody.py`)

Génère des phrasés **intentionnels** (contour + motif + ancrage), pas du random.
On travaille en **degrés de gamme** (rester juste par construction).

### 6.1 Conversion
- `degree_to_midi(degree, root_midi, scale_intervals) -> int` : degré 0 = root, 1 = 2e note,
  7 = root+octave, -1 = sous la tonique. Gère les octaves.
- `snap_to_scale(midi, root_midi, scale_intervals) -> int` : ramène une note sur le degré le
  plus proche (utiliser après transposition/inversion d'un motif).

### 6.2 Contours — `CONTOURS` (noms exacts)
`arch` (monte puis descend), `inv_arch` (descend puis monte), `ascending`, `descending`,
`wave`. Le climax d'un `arch` tombe au milieu de la phrase.

### 6.3 `PhraseConfig`
| Champ | Défaut | Rôle |
|---|---|---|
| `root_midi` | `60` | tonique MIDI |
| `scale_intervals` | `[0,2,4,5,7,9,11]` | intervalles de la gamme |
| `contour` | `"arch"` | forme globale |
| `range_degrees` | `8` | étendue verticale (en degrés) |
| `low_degree` | `0` | degré le plus bas |
| `step_ratio` | `0.78` | proportion visée de mouvements conjoints |
| `rest_prob` | `0.18` | probabilité de silence (respiration) |
| `leap_recover` | `True` | compenser les sauts par mouvement contraire |

### 6.4 Génération
- `generate_phrase(positions, cfg, rng, chord_degrees_at=None) -> List[(beat, midi|None)]` :
  `positions` = beats où une note PEUT tomber ; `rng` = `np.random.Generator` (seed pour
  reproductibilité) ; `chord_degrees_at(beat)` optionnel renvoie les degrés de l'accord
  courant pour **ancrer les temps forts**. `None` dans la sortie = silence.
- `vary_motif(motif, rng, transpose=0, invert=False, cfg=None) -> motif` : crée une variation
  (transposition en demi-tons, inversion autour de la 1re note). **Re-snapper** ensuite.

### 6.5 Notes étrangères expressives (le moteur de l'émotion)
- `add_expressive_tones(notes, chord_at, scale_intervals, root_midi, rng, climax_beat=None,
  bpbar=4.0, appoggiatura_at_climax=True, passing_prob=0.4, neighbor_prob=0.25,
  suspension_prob=0.15, blue_prob=0.0) -> List[(beat, midi)]` :
  décore une mélodie de notes étrangères **toutes dissonantes avec l'accord local ET
  résolues par pas**. `chord_at(beat)` doit renvoyer les notes MIDI de l'accord courant.
  Si `climax_beat` fourni : pose une **appoggiature** (le « soupir ») sur la note la plus
  proche du climax → pic émotionnel. Sortie triée par beat, entrée non mutée.

> **Quand l'utiliser :** générer la phrase (`generate_phrase`), placer le climax via le
> contour, puis `add_expressive_tones` avec `climax_beat` pour le sommet émotionnel.

---

## 7. Transformations rythmiques (`knowledge/rhythm.py`)

Toutes **pures** (ne mutent pas l'entrée), opèrent sur des `Note`. **Loi clé** : un feel ne
se réduit jamais à un décalage temporel — toute transfo qui déplace le timing **ajuste aussi
la vélocité** (sinon ça sonne mécanique). Vélocité bornée [0.05, 1.0], timing ≥ 0.

- `ms_to_beats(ms, tempo) -> float` : conversion millisecondes → beats.
- `syncopate(notes, bpbar=4.0, strength=1.0, cfg=None)` : accentue les contretemps,
  dé-accentue les temps forts (n'altère QUE les vélocités). Groove/vie.
- `push(notes, amount_beats=0.5, bpbar=4.0, which="downbeats", cfg=None)` /
  `anticipate(...)` (alias) : avance certaines notes d'une croche AVANT le temps + accent.
  `which` = `"downbeats"` ou `"all"`. Urgence/élan.
- `laid_back(notes, delay_beats=0.04, velocity_contrast=0.25, bpbar=4.0)` : retarde TOUT
  **avec** un motif de vélocité fort/faible (jamais sans contraste). Feel relax/posé.
- `hemiola(bars=1, bpbar=4.0, unit=0.5, base_vel=0.6, accent=0.25, pitch=60, dur=0.25)` :
  **génère** des Notes groupées en 3 sur une métrique en 4 (3-contre-4). Tension « qui roule ».
- `break_section(notes, bar_to_silence, bpbar=4.0, crash=True, crash_pitch=49,
  crash_lead_beats=0.5, crash_vel=0.6)` : troue une mesure entière (le « drop ») + crash avant.
- `density_accelerate(pitches, bars=4, bpbar=4.0, subdivisions=[2,4,8,16], base_vel=0.55,
  ramp=0.25, accent_head=0.15, dur=0.2)` : **génère** une montée de tension (densité +
  vélocité qui accélèrent, empile `pitches` à chaque pas).
- `displace(notes, shift_beats=0.5, bars_to_shift=(1,2), bpbar=4.0, cfg=None)` : décale un
  motif sur certaines mesures (dans la mesure, modulo bpbar) + accent, puis recale → tension/résolution.
- `humanize(notes, timing_ms=8.0, vel_pattern=None, tempo=100.0, bpbar=4.0, rng=None)` :
  micro-jitter de timing **triangulaire borné** (±timing_ms) + vélocités en **motif métrique
  répété** (pas du bruit). À passer en dernier sur toute piste jouée.

`RhythmConfig` (cfg optionnel) : `accent_boost=0.22`, `deaccent_cut=0.18`,
`laidback_contrast=0.25`, `push_eighth=0.5`, `jitter_ms=8.0`, `vel_jitter=0.04`.

---

## 8. Les 10 principes (résumé actionnable)

Réf. complète : `knowledge/principes_generation.md`. Méta-leçon : *le hasard non structuré
sonne faux ; la musique = hasard **contraint** (choix locaux libres dans des structures
globales fortes)*.

1. **Hasard contraint** — chaque événement dépend de son contexte ; le hasard ne choisit que
   parmi des candidats déjà valides (marche pondérée). Toujours une **seed**.
2. **Contour global** — un paramètre dominant (hauteur, énergie, densité, cutoff) suit une
   forme avec **UN seul climax** vers les **~2/3** de la durée.
3. **Mouvement conjoint** — 70–80 % de pas (≤1 degré), sauts rares et **compensés** par
   mouvement contraire. (Exception : basse funk/disco = sauts dominants mais **ancrés**.)
4. **Travailler en degrés de gamme**, pas en demi-tons bruts → juste par construction.
5. **Ancrage harmonique** — notes de l'accord courant sur les **temps forts** ; notes
   étrangères tolérées sur les temps faibles. Basse = fondamentale sur le temps 1.
6. **Motif + variation** — cellule courte répétée et variée (transpose/inverse/rétrograde/
   augmente). Forme validée : **A → A' → B (climax) → A**.
7. **Respiration** — des silences, surtout en **fin de phrase**, plutôt sur temps faibles.
   Enlever est une décision aussi forte qu'ajouter.
8. **Humanisation corrélée** — feel **systématique** (laid-back) + micro-jitter **borné**
   (triangulaire ±5–12 ms, pas gaussien large) ; vélocités en **motif métrique**. Timing et
   vélocité **indissociables**.
9. **Swing = ratio** (pas un décalage uniforme) — la croche faible tombe à `ratio` du temps :
   0.5 droit, 0.55–0.58 léger, 0.6–0.62 net (lo-fi/hip-hop), 0.66 triolet. **Cohérent sur
   toutes les pistes** (paramètre global). 0.5 est une valeur valide (house).
10. **Variation à l'échelle de la section** — squelette constant + petites variations
    périodiques (fill /4 mesures, hat ouvert, ghost) pour casser la boucle.

### Les 3 piliers de la tension (réf. `tension_les_trois_piliers.md`)
Tout tension = **contrat : instabilité → résolution attendue**. Sans résolution, ce n'est pas
de l'audace, c'est une erreur. Hiérarchie d'investissement : **mélodie > rythme > harmonie**.

- **Harmonique** (faible seule) : **voice leading OBLIGATOIRE**. Vocabulaire sûr =
  7/9/♭9/♯9, sus4→3, emprunts modaux (iv, ♭VI, ♭VII), V/V, dim de passage. **Plafond = ♯9**
  (au-delà sonne faux en contexte pop/lo-fi).
- **Mélodique** (le moteur de l'émotion) : **notes étrangères dissonantes RÉSOLUES par pas**
  (passing, neighbor, **appoggiature** = le « soupir » à poser au climax, suspension 4-3,
  blue note, anticipation). Une étrangère n'a de sens **que relativement à l'accord**.
- **Rythmique** (autonome, puissant) : syncope, push, break, density-accel, hémiole,
  displacement. **Jamais décaler le timing sans ajuster les vélocités.**

---

## 9. Recettes par genre (valeurs validées à l'oreille)

| Genre | Tempo | Gamme / tonalité | Swing | Drums | Instruments clés |
|---|---|---|---|---|---|
| **Lo-fi** | ~75 | major (ex C) | **0.62** sur croches | kick doux, snare/rim, hats feutrés | e-piano `fm` (ratio 1), pads `synth saw`, bitcrush léger, reverb douce |
| **House** | ~125 | natural_minor (ex Cm) | **0.5 (DROIT)** volontaire | kick **sur chaque temps**, clap/snare temps 2&4, hats offbeat | bass `synth saw` cutoff~700, chords `saw` cutoff~1700 q~1.4, lead `square` |
| **Drill/Trap** | ~142 (perçu ~71) | **phrygian** (sombre, ex C#) | **0.54 sur les DOUBLES-croches** | hats doubles + **rolls**, kick syncopé, snare/clap sur temps 3 | **808** glissé (glide 7, decay 1.1, drive 2.2) sur fondamentales, cloche `fm` aiguë |
| **Ambient** | ~64 | **dorian** (ex D) | **∅ inapplicable** | aucune (pas de grille) | pads `synth saw` larges (voices 5, detune 22, a/r longs), drone `triangle`, cloches `fm`, longue reverb |
| **Funk/Disco** | ~114 | **dorian** (ex E) | **0.55 sur doubles-croches** | hats 16e ghost+accents, kick & basse partagent le **pocket** (même micro-timing) | basse `fm` (ratio 1, index 2.4) **saut-dominante** mais ancrée, stabs `saw` cutoff~1700, cuivres `saw` cutoff~3000 |

Points clés par genre :
- **House** : pas de swing (0.5) est un **choix**, pas un oubli. Énergie via build/sidechain
  (entrées progressives, sweep de cutoff montant vers le climax).
- **Drill** : le **808 suit la fondamentale** de chaque accord et **glisse** entre les notes ;
  les **rolls de hats** + motif de vélocité sont décisifs (sans eux : « sonne mort »).
- **Ambient** : P2 (contour d'intensité : cutoff/gain qui s'ouvrent) + P7 (respiration)
  portent tout. Pas de rythme métrique.
- **Funk** : la basse fait ~77 % de **sauts** (octaves/quintes) — c'est l'idiome correct,
  sauvé par l'ancrage (P5) et l'organisation en motif, pas par la rareté des sauts.

---

## 10. Exemples JSON complets

### 10.1 Song minimal complet (une basse + une mélodie)
```json
{
  "name": "demo", "tempo": 90.0, "key": "C", "scale": "major", "time_sig": [4, 4],
  "tracks": [
    {
      "name": "bass",
      "instrument": {"type": "synth", "wave": "saw", "cutoff": 600, "q": 0.7, "amp": 0.8},
      "events": [
        {"kind": "note", "pitch": 36, "start": 0.0, "dur": 1.0, "vel": 0.9},
        {"kind": "note", "pitch": 36, "start": 1.0, "dur": 1.0, "vel": 0.8},
        {"kind": "note", "pitch": 43, "start": 2.0, "dur": 1.0, "vel": 0.85},
        {"kind": "note", "pitch": 41, "start": 3.0, "dur": 1.0, "vel": 0.8}
      ],
      "fx": [], "automation": [], "gain": 1.0, "pan": 0.0, "mute": false, "solo": false
    },
    {
      "name": "lead",
      "instrument": {"type": "fm", "ratio": 1.0, "index": 2.5, "index_decay": 2.0},
      "events": [
        {"kind": "note", "pitch": 67, "start": 0.0, "dur": 0.5, "vel": 0.7},
        {"kind": "note", "pitch": 69, "start": 0.5, "dur": 0.5, "vel": 0.65},
        {"kind": "note", "pitch": 72, "start": 1.0, "dur": 1.0, "vel": 0.8}
      ],
      "fx": [], "automation": [], "gain": 0.9, "pan": 0.1, "mute": false, "solo": false
    }
  ],
  "sections": [{"name": "A", "start": 0.0, "length": 4.0}],
  "master_fx": []
}
```

### 10.2 Piste de batterie (1 mesure de boom-bap)
```json
{
  "name": "drums",
  "instrument": {"type": "drums", "amp_decay": 7, "noise_mix": 0.6},
  "events": [
    {"kind": "note", "pitch": 36, "start": 0.0, "dur": 0.5, "vel": 1.0},
    {"kind": "note", "pitch": 42, "start": 0.0, "dur": 0.2, "vel": 0.6},
    {"kind": "note", "pitch": 42, "start": 0.5, "dur": 0.2, "vel": 0.3},
    {"kind": "note", "pitch": 38, "start": 1.0, "dur": 0.3, "vel": 0.9},
    {"kind": "note", "pitch": 42, "start": 1.0, "dur": 0.2, "vel": 0.5},
    {"kind": "note", "pitch": 42, "start": 1.5, "dur": 0.2, "vel": 0.3},
    {"kind": "note", "pitch": 36, "start": 2.5, "dur": 0.5, "vel": 0.95},
    {"kind": "note", "pitch": 38, "start": 3.0, "dur": 0.3, "vel": 0.9},
    {"kind": "note", "pitch": 46, "start": 3.5, "dur": 0.3, "vel": 0.5}
  ],
  "fx": [], "automation": [], "gain": 1.0, "pan": 0.0, "mute": false, "solo": false
}
```

### 10.3 Piste avec chaîne de FX + automation (pad atmosphérique)
```json
{
  "name": "pad",
  "instrument": {"type": "synth", "wave": "saw", "a": 1.2, "d": 1.5, "s": 0.8,
                 "r": 3.0, "cutoff": 1200, "q": 0.5, "voices": 5, "detune": 22.0, "amp": 0.6},
  "events": [
    {"kind": "note", "pitch": 60, "start": 0.0, "dur": 8.0, "vel": 0.6},
    {"kind": "note", "pitch": 64, "start": 0.0, "dur": 8.0, "vel": 0.6},
    {"kind": "note", "pitch": 67, "start": 0.0, "dur": 8.0, "vel": 0.6}
  ],
  "fx": [
    {"type": "eq", "params": {"highpass": 120, "lowpass": 6000}},
    {"type": "reverb", "params": {"decay": 2.5, "mix": 0.35, "damp": 5000}},
    {"type": "delay", "params": {"time_beats": 0.75, "feedback": 0.3, "mix": 0.2}}
  ],
  "automation": [
    {"target": "instrument.cutoff", "points": [[0.0, 600], [8.0, 4000]]}
  ],
  "gain": 0.8, "pan": 0.0, "mute": false, "solo": false
}
```

---

## 11. Workflow de composition recommandé

1. Choisir **tempo / gamme / tonalité** selon le genre (§9).
2. **Harmonie** : `progression(root, romans, key)` → `lead_voicings` (jamais d'accords bruts).
3. **Basse** : fondamentale de l'accord sur le temps 1 (P5), registre grave.
4. **Mélodie** : `generate_phrase` (contour arch, climax aux 2/3) → `vary_motif` pour la forme
   A/A'/B/A → `add_expressive_tones` avec `climax_beat` (appoggiature au sommet).
5. **Drums** : pattern du genre, swing au bon ratio (§9), vélocités en motif métrique.
6. **Groove** : appliquer `syncopate`/`push`/`laid_back` selon le feel, puis `humanize` en
   dernier sur les pistes jouées (timing + vélocité couplés).
7. **Mix** : `gain`/`pan` par piste, FX (eq pour nettoyer, reverb/delay pour l'espace,
   compressor/saturate pour le corps), `master_fx` pour la cohésion finale.
8. **Forme** : `sections` + variation périodique (P10) ; build/drop via `density_accelerate`
   et `break_section`.

---

## Annexe — Capacités récentes & limites connues

### Capacités ajoutées (2026-06-06) — utilisables
- **Params drums imbriqués OK** : `{"type":"drums","kick":{"f0":130,...},"snare":{"tone":...}}`
  fonctionne maintenant — `render_drums` fusionne le sous-dict de la pièce courante par-dessus
  les params plats. Tu peux donc régler chaque pièce (kick/snare/clap/hat/openhat) séparément
  sur UNE seule piste drums. (Le format plat reste accepté aussi.)
- **`delay` `pingpong` OK** : `{"type":"delay","time_beats":0.5,"feedback":0.4,"mix":0.3,"pingpong":true}`
  produit des échos alternés gauche/droite (vraie largeur stéréo). Sans `pingpong`, delay mono.
- **Automation RENDUE** : `track.automation = [{"target":"cutoff","points":[[0,400],[8,6000],[16,400]]}]`
  est interprétée au rendu. Targets : `"cutoff"` (filter sweep, valeur en **Hz**, passe-bas
  variable — parfait pour un build/drop) et `"gain"`/`"volume"`/`"amp"` (fade in/out, multiplie
  l'amplitude). Points = `[beat, valeur]`, interpolés linéairement.
- **Clips audio (samples)** : events `{"kind":"clip","sample":"samples/x.wav","start":beat,
  "gain":1.0,"offset":0,"length":null,"pitch_shift":0}` sur une piste. `pitch_shift` en demi-tons
  (resample, change aussi la durée). Le dossier `samples/` doit contenir les .wav.

### Limites encore présentes
- **`time_sig` non-4/4** : `beats_per_bar = num*4/den` est correct, mais les heuristiques
  mélodiques/rythmiques (`_is_strong`, etc.) supposent le 4/4 (temps forts = beats entiers).
  Hors 4/4 = approximatif.
- **`key`/`scale` du Song = informatifs** : AUCUNE transposition/filtrage automatique au rendu.
  Tu DOIS poser les bonnes hauteurs toi-même (via `get_progression`/`get_melody` qui respectent
  la gamme). Ne crois pas que `scale` "corrige" des notes fausses. La validation automatique
  signalera si trop de notes sortent de la gamme.
- **`808` `decay`** : la traîne dépend de `dur + tail` ; cale `decay` à l'oreille.
