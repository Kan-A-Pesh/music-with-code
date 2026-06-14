# Les trois piliers de la tension contrôlée (11e principe)

> **D'où vient ce document.** L'utilisateur a observé que le générateur « ne
> produit jamais de dissonance ni de choc » : il est *correct* mais jamais
> *risqué/émouvant*. On a donc enquêté sur la **tension contrôlée** — comment
> introduire de l'instabilité expressive **qui se résout**. Méthode imposée :
> *« comprendre ce qui est possible AVANT de brancher un LLM — si moi je n'y
> arrive pas, un LLM n'y arrivera pas non plus »*. Chaque affirmation ci-dessous
> est adossée à un banc d'essai isolé, écouté et jugé par l'utilisateur
> (exp09→exp12, juin 2026).

## La thèse centrale (et son résultat le plus important)

La tension a **trois leviers indépendants** : l'**harmonie** (les accords), la
**mélodie** (les notes étrangères), le **rythme** (le placement). On les a testés
séparément. Verdict net et un peu contre-intuitif :

> **L'émotion vient surtout de la MÉLODIE et du RYTHME, presque pas de la
> complexité harmonique.** Une ligne mélodique qui « chante » (notes étrangères
> résolues) émeut *bien plus* qu'un empilement d'accords sophistiqués. Les
> accords jazz complexes, joués nus, n'émeuvent pas — et passé un certain point
> ils sonnent juste *faux*.

C'est une boussole pour le générateur : **pour rendre la musique vivante,
investir dans la mélodie expressive et le placement rythmique, pas dans des
grilles d'accords alambiquées.**

Et un invariant qui traverse les trois piliers :

> **Toute tension est un contrat : instabilité → résolution attendue.** Une
> tension non résolue (ou mal résolue) ne « choque » pas joliment, elle frustre.
> Le frisson, c'est le frottement bref *suivi du soulagement*.

---

## Pilier 1 — Tension HARMONIQUE (la plus limitée)

*Bancs : exp09 (diagnostic), exp10 (limites).*

### Le prérequis non négociable : le voice leading

**La découverte la plus rentable de toute l'enquête.** Le premier essai de
tension (exp08) sonnait « forcé/faux ». La cause n'était **pas** les tensions :
c'était que les accords étaient **empilés en position fondamentale brute**
(`theory.chord()` direct), donc **toutes les voix sautaient en bloc** à chaque
changement. En conduisant les voix correctement (garder les notes communes,
bouger chaque voix du plus petit intervalle — cf. `voicing.py`), **les mêmes
tensions sonnent toutes justes.**

> **Règle absolue : ne jamais enchaîner des accords sans voice leading.** C'est le
> principe P3 (mouvement conjoint) appliqué à l'harmonie. ~80 % du « faux »
> harmonique perçu venait de là, pas du choix des accords.

### Ce qui marche / la limite

Gradient de dissonance testé sur une dominante (G→C), du doux au cassé :

| Accord | Verdict | Note |
|---|---|---|
| G7 (dominante simple) | ✅ | repos relatif |
| G9 (+9) | ✅ | riche, jazzy doux |
| G7♭9 | ✅ | tendu, dramatique |
| G7♯9 (« Hendrix ») | ✅ **limite haute** | rock/funk, encore expressif |
| G7alt (altéré complet) | ❌ **trop** | sonne faux dans un contexte pop/lo-fi |
| cluster chromatique | ❌ cassé | (repère négatif) |

Idiomes avancés testés : **seul l'accord diminué de passage** (C→C♯dim7→Dm)
convainc. Substitution tritonique, ii-V altéré, napolitain (♭II), médiante
chromatique → **non retenus** (trop « jazz » pour le goût/contexte visé). Cohérent
avec la limite ci-dessus : le ii-V altéré contient le G7alt déjà rejeté.

### À retenir pour le code
- Voice-leader **systématiquement** (`voicing.lead_voicings`).
- Vocabulaire harmonique sûr : 7e/9e, ♭9, ♯9, **suspensions sus4→3**, **emprunts
  modaux** (iv mineur « IV→iv→I » très émouvant, ♭VI, ♭VII), **V7 secondaire**
  (V/V), **dim de passage**. S'arrêter là.
- Plafond de densité : **♯9**. Au-delà = risque de fausseté.

---

## Pilier 2 — Tension MÉLODIQUE (le moteur de l'émotion)

*Banc : exp11. **Hypothèse centrale du projet, prouvée à l'oreille.***

Une mélodie faite **uniquement de notes d'accord** est juste mais plate (c'est ce
que produit le générateur actuel). Ajouter des **notes étrangères** (non
harmoniques) qui se résolvent la fait **chanter** — et l'écart émotionnel avec la
version plate est *net*, bien plus marqué que tout ce qu'apporte l'harmonie.

### La règle de construction d'une note étrangère

1. Elle est **dissonante** avec l'accord courant → elle tombe *entre* les notes
   d'accord (une 2de, 4te, ♭3, etc.).
2. Elle **résout par pas** (½ ou 1 ton) vers une note d'accord.
3. Le *placement* détermine le type (sur temps faible = passage ; sautée et
   accentuée sur temps fort = appoggiature).

⚠️ **Erreur à ne pas refaire (exp08)** : « note de tension = cible − 1 demi-ton »
aveugle. Une note étrangère n'a de sens que *relativement à l'accord* ; un demi-ton
chromatique posé au hasard est juste une fausse note.

### Vocabulaire validé (tout marche)

| Type | Mécanique | Effet |
|---|---|---|
| **Passing** | note de passage entre 2 notes d'accord, temps faible | fluidité, mouvement |
| **Neighbor** (broderie) | quitte une note d'accord d'un pas et y revient (E-F-E) | ornement, vie |
| **Appoggiature** | **saut** sur la dissonance **accentuée** sur temps fort → résout par pas (souvent ↓) | **le « soupir », le plus expressif** |
| **Suspension 4-3** | note de l'accord précédent retenue, devient dissonante sur l'appui, puis résout | attente → soulagement |
| **Blue note** | ♭3 (ou ♭5/♭7) sur contexte majeur, résolue par pas | idiome blues/soul |
| **Anticipation** | note d'arrivée jouée juste avant le changement | élan, urgence |
| **Double appoggiature** | deux étrangères qui résolvent ensemble | riche, romantique |

> **L'appoggiature est l'outil le plus puissant** : c'est le « soupir » de la
> musique romantique (saut sur une dissonance accentuée, qui retombe). À placer
> sur les sommets de phrase et les appuis émotionnels.

### À retenir pour le code
- Le générateur mélodique (`melody.py`) doit, en plus de l'ancrage sur les notes
  d'accord (P5), **insérer des notes étrangères résolues** — surtout des
  appoggiatures aux points culminants (lien avec P2 : le climax + une appoggiature
  = le pic émotionnel).
- Réutiliser le **contour** (P2) pour placer le sommet, et y poser l'appoggiature.

---

## Pilier 3 — Tension RYTHMIQUE (levier autonome et puissant)

*Banc : exp12. Mêmes notes partout, seul le placement change → l'effet est donc
purement rythmique.*

Le placement temporel **seul** crée de la tension/du groove « net ». La tension
rythmique naît de la **contradiction avec la pulsation attendue** : l'oreille
prédit le prochain accent ; jouer ailleurs tend, retomber sur la grille résout.

### Vocabulaire validé

| Type | Mécanique | Effet |
|---|---|---|
| **Syncope** | accents sur les contretemps (« et ») au lieu des temps | groove, vie |
| **Push / anticipation** | l'événement arrive une croche *avant* le temps | urgence, élan en avant |
| **Break** | un trou/silence d'une mesure puis reprise | tension/relâche (le « drop ») |
| **Density accel** | la densité accélère (croches→doubles→triples) | montée de tension |
| **Hémiole** | groupement en 3 sur une métrique en 4 (3-contre-4) | « roule » contre la mesure |
| **Displacement** | un motif décalé d'une croche puis recalé | tension → résolution claire |

### L'échec instructif : le laid-back « nu »

Le **laid-back** (tout en retard de ~+0.09 beat) a sonné « étrange/plat ». Cause
identifiée par l'utilisateur : on a décalé le timing **en gardant toutes les notes
à la même vélocité**. 

> **Leçon (raffine P8) : timing-shift et velocity-pattern sont indissociables.**
> Un feel (laid-back, push) ne se réduit pas à un décalage temporel — il a besoin
> du **contraste de vélocité** (accents forts/faibles en motif). Le retard *sans*
> dynamique sonne mécanique, pas humain. → Toujours coupler déviation de timing **et**
> motif de vélocité.

### À retenir pour le code
- Exposer ces mécanismes comme transformations rythmiques applicables à n'importe
  quelle piste (syncoper, pousser, briser, accélérer la densité).
- **Break + density-accel** sont les outils de structure (build/drop) — lien avec
  P2 (contour d'énergie) et P10 (variation de section).
- Ne jamais décaler le timing sans ajuster les vélocités.

---

## Synthèse : tableau des trois piliers

| | Force émotionnelle | Mécanismes sûrs | Limite / piège |
|---|---|---|---|
| **Harmonique** | faible seule | 7/9/♭9/♯9, sus4→3, emprunts iv/♭VI/♭VII, V/V, dim passage | plafond = ♯9 ; **voice leading obligatoire** |
| **Mélodique** | **forte** (le moteur) | passing, neighbor, appoggiature, suspension, blue, anticipation, double-appogg | étrangère = dissonante avec l'accord **+** résolue par pas |
| **Rythmique** | forte, autonome | syncope, push, break, density-accel, hémiole, displacement | timing **+** vélocité indissociables |

**Invariant des trois :** tension → **résolution** attendue. Sans la résolution,
ce n'est pas de l'audace, c'est une erreur.

**Priorité d'investissement pour « rendre vivant » :** mélodie (appoggiatures aux
sommets) > rythme (syncope/push/break) > harmonie (couleur d'appoint, jamais le
cœur). Cette hiérarchie est le principal acquis de l'enquête.

---

## Implications pour le 11e principe et la suite

- **P11 « Tension contrôlée » est confirmé**, mais reformulé : *non pas « ajouter
  des accords complexes » mais « faire chanter la mélodie (notes étrangères
  résolues) et jouer le placement rythmique, sur un socle harmonique
  voice-leadé »*.
- **Lien avec les 10 principes** : P11 ne remplace rien, il ajoute la couche
  *expressive* par-dessus la couche *correcte*. Une appoggiature se pose sur le
  climax du contour (P2), respecte l'ancrage en résolvant sur une note d'accord
  (P5), et le placement rythmique prolonge P8/P9.
- **Prochaine étape de code** : intégrer ce vocabulaire dans le moteur
  (`voicing.py` déjà fait ; étendre `melody.py` aux notes étrangères ;
  transformations rythmiques) puis régénérer un morceau complet « vivant » à
  comparer au lo-fi initial.
- **Seulement ensuite, le LLM** : sa tâche sera de *décider où* poser ces tensions
  (quel sommet mérite une appoggiature, où briser le rythme) — un choix de goût
  contextuel. Mais les briques, elles, sont désormais comprises et sûres.
