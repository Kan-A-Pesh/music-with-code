# 🎵 music-with-code

> **Apprendre à une IA à composer de la *bonne* musique — multipiste, éditable, et qui sonne bien — en code pur.**

Un bac à sable de recherche : au lieu de générer un spectrogramme monolithique
(comme Suno/Udio, impossible à désassembler), un **agent IA compose note par
note, piste par piste**, sur un mini-DAW écrit en Python. Le résultat est un
projet **multipiste éditable** (`song.json`) — on peut changer le kick, retirer
le chant, déplacer une note — rendu en WAV de façon déterministe.

Tout est validé **à l'oreille** par un humain, de façon itérative : on propose
une règle → on l'implémente → on écoute → on garde, jette ou affine. La base de
connaissance (`knowledge/`) est le fruit de cette boucle.

🎧 **[Écouter les démos →](demos/)** (funk, drill, lo-fi, ambient — générées par l'agent)

---

## Pourquoi c'est différent des générateurs audio classiques

| Générateurs audio (spectrogramme) | music-with-code (symbolique) |
|---|---|
| Sortie = un fichier audio figé | Sortie = un projet **éditable** (`song.json`) |
| Impossible d'isoler/modifier une piste | Chaque piste, note, effet est **modifiable** |
| « Boîte noire » | Pipeline **inspectable** de bout en bout |
| Régénérer = tout refaire | Changer le kick ≠ régénérer le reste |

L'IA prend les décisions **de composition** (structure, progression, mélodie,
choix des sons, mixage) via des **appels d'outils** sur le DAW ; le moteur
réalise et garantit la justesse.

---

## Architecture

```
brief texte
   │
   ▼
┌─────────────────────────────────────────┐
│  AGENT  (TypeScript · Vercel AI SDK)     │   agent/src/
│  appelle des "tools DAW" :               │
│   set_song_meta · add_track · get_melody │
│   add_notes · add_fx · add_automation …  │
└─────────────────────────────────────────┘
   │ produit / édite
   ▼
   song.json  ──────────►  MOTEUR (Python · numpy/scipy)      engine/
   (projet éditable)        instruments · effets · mastering
   │                              │
   │   ◄── PostHook validation ───┤   (style Cursor : si la compo
   │       (rythme, gamme,        │    a un défaut, l'agent corrige
   │        longueur, mix)        │    avant livraison)
   ▼                              ▼
                              track.wav
```

- **`engine/`** — le DAW en code pur : `song.py` (format projet), `instruments.py`
  (synthés + lecteur de samples), `fx.py` (11 effets), `render.py` (rendu + mastering auto),
  `mastering.py`, `presets.py` (catalogue d'instruments), `music_tools.py` (pont vers l'agent).
- **`agent/src/`** — l'agent : `compose.ts` (boucle + PostHook), `tools.ts` (outils DAW),
  `validate.ts` (validation programmatique), `logger.ts` (journalise chaque run pour un futur fine-tuning).
- **`knowledge/`** — la **recherche** : règles de composition validées à l'oreille
  (`melody.py`, `voicing.py`, `groove.py`, `rhythm.py`) + les **papiers** (voir plus bas).
- **`samples/`** — 68 samples **CC0 / domaine public** (piano Steinway, Rhodes, cordes,
  guitares, basse, orgue, TR-808…). Licences dans `samples/*/CREDITS.md`.
- **`demos/`** — morceaux générés, avec leur projet `.song.json` et les détails.

---

## La recherche : ce qu'on a appris

Trois documents condensent les découvertes, **toutes validées à l'oreille** :

### 📄 [`knowledge/principes_generation.md`](knowledge/principes_generation.md) — 10 principes de composition
La leçon centrale : **le hasard non structuré sonne faux ; la musique est du
hasard *contraint*.** Contour mélodique avec climax unique, 70-80 % de mouvement
conjoint, notes d'accord sur les temps forts, motif répété varié, respiration,
humanisation *corrélée* (timing + vélocité ensemble), swing = ratio… Validés en
A/B sur **5 genres** (lo-fi, house, drill, ambient, funk).

### 📄 [`knowledge/tension_les_trois_piliers.md`](knowledge/tension_les_trois_piliers.md) — d'où vient l'émotion
Découverte contre-intuitive : **l'émotion vient surtout de la mélodie et du
rythme, presque pas de la complexité des accords.** Une ligne qui « chante »
(notes étrangères résolues : appoggiature, passing, suspension) émeut bien plus
qu'un empilement d'accords sophistiqués. Le **voice leading** est non négociable.

### 📄 [`docs/research/partie2_harmonie.md`](docs/research/partie2_harmonie.md) — notes d'harmonie
Intervalles, gammes/modes, accords, progressions, conduite des voix — la
théorie de référence (sourcée) sur laquelle s'appuie le moteur.

### Découverte sur les modèles
Benchmark de plusieurs LLM sur la **même tâche de composition** (chaînes de
20-50 appels d'outils) :

| Modèle | Verdict | Coût relatif |
|---|---|---|
| **DeepSeek V3.2** ⭐ | meilleur rythme + mélodie | **~15× moins cher** que Sonnet |
| Claude Sonnet 4.5 | très bon, référence | base |
| Claude Haiku 4.5 | correct, rythme/mélodie plus faibles | ~3× moins cher |
| GPT-5-mini | correct mais très lent | ~10× moins cher |
| Gemini Flash/Pro, Kimi K2 | ❌ ne tiennent pas les longues chaînes d'outils | — |

→ DeepSeek V3.2 est le modèle par défaut : meilleure qualité **et** coût minimal.

---

## Démarrage rapide

**Pré-requis :** Python 3.12, Node 22, [`uv`](https://github.com/astral-sh/uv).

```bash
# 1. Moteur Python
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python numpy scipy

# 2. Agent (TypeScript)
cd agent && pnpm install && cd ..

# 3. Clé AI Gateway (Vercel) — accès aux modèles
echo "AI_GATEWAY_API_KEY=vck_..." > .env

# 4. Composer un morceau
cd agent
node --env-file=../.env src/compose.ts "lo-fi chill, piano et guitare" --out ../renders/out
#   → renders/out/v1.wav  +  renders/out/v1.song.json (éditable)
#   -n 3  pour 3 variantes  ·  --model pour changer de LLM
```

Rendre un `song.json` modifié à la main, sans IA :
```bash
.venv/bin/python engine/render_json.py mon_projet.song.json sortie.wav
```

---

## État du projet

✅ Pipeline complet (agent → DAW → WAV) · 68 samples CC0 · 11 effets · mastering
auto · 5 genres validés · dataset d'annotation pour fine-tuning.

🚧 Connu : l'équilibrage des sons très brillants (cloches) reste à affiner ;
variation des morceaux longs perfectible.

---

## Licence & crédits

Code sous licence MIT (voir `LICENSE`). Samples audio sous **CC0 / domaine
public** — attribution détaillée dans `samples/drums/CREDITS.md` et
`samples/instruments/CREDITS.md` (TR-808 de Michael Fischer, VCSL, University of
Iowa MIS, FreePats).

*Projet de recherche exploratoire — co-construit par itérations validées à l'oreille.*
