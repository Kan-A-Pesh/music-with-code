# Principes généraux de génération musicale

> **But de ce document.** Capitaliser ce qui transforme une sortie *correcte mais
> random* en une sortie qui *sonne intentionnelle*. Les exemples viennent de la
> lo-fi (exp02 groove, exp03 mélodie), mais **chaque principe est formulé pour
> être réutilisable sur n'importe quel genre**. C'est la base de connaissance
> « comment générer de la bonne musique », confrontée à l'oreille (validée par
> l'utilisateur le 2026-06-02).
>
> Règle de lecture : chaque section donne **(1) le piège**, **(2) le principe
> général**, **(3) comment le rendre paramétrable en code**, **(4) les boutons à
> exposer**. Voir `melody.py` et `groove.py` pour l'implémentation.

---

## Méta-leçon (le fil rouge de tout le document)

Les deux améliorations validées — groove et mélodie — reposent sur **le même
constat** :

> **Le hasard non structuré sonne faux. La musique est faite de hasard
> *contraint* : des choix locaux libres, à l'intérieur de structures globales
> fortes.**

Concrètement, « bien sonner » = équilibrer **trois tensions** :

| Tension | Trop d'un côté | Trop de l'autre | La musique vit dans |
|---|---|---|---|
| **Ordre ↔ Surprise** | robotique, ennuyeux | random, incohérent | la répétition *variée* |
| **Tension ↔ Repos** | fatigant, sans but | plat, mou | des arcs qui montent puis résolvent |
| **Grille ↔ Humain** | mécanique, raide | brouillon, faux | micro-déviations *corrélées* |

Tout le reste du document décline ces trois tensions. Quand une génération
« erre » ou « sonne robotique », demander : *laquelle des trois est déséquilibrée ?*

---

## Principe 1 — Hasard contraint, pas hasard pur

**Le piège.** `rng.choice(notes)` ou `rng.choice(rythmes)` produit une suite sans
mémoire : chaque événement ignore les précédents. L'oreille, elle, *cherche* des
relations. Sans relation → « ça erre » (verdict exact sur l'ancienne mélodie).

**Le principe général.** Un événement musical doit dépendre de **son contexte** :
ce qui précède (continuité), où on en est dans la structure (direction), et la
fonction du moment (temps fort/faible, début/fin de phrase). Le hasard ne sert
qu'à **choisir parmi les options déjà jugées valides**, pas à choisir tout court.

**Rendre ça paramétrable.**
- Remplacer `choice(tout)` par `choice(candidats, p=poids)` où les poids viennent
  de règles contextuelles.
- Pattern réutilisable : `candidats = f(état_précédent)` puis
  `poids = g(cible_structurelle, fonction_du_temps)` puis tirage pondéré.
- C'est une **marche pondérée** (weighted walk), applicable aux hauteurs, aux
  durées, aux vélocités, au choix d'accords.

**Boutons.** `randomness` (température du tirage : 0 = toujours l'option la plus
probable, 1 = quasi uniforme). Exposer une **seed** pour la reproductibilité
(non négociable dans une sandbox de recherche).

---

## Principe 2 — Toujours une forme globale (contour / arc)

**Le piège.** Une suite d'événements localement corrects mais sans **trajectoire
d'ensemble** n'a pas de « propos ». On ne sait pas où la phrase va.

**Le principe général.** Imposer une **enveloppe macro** au paramètre dominant et
laisser le détail local osciller autour. En mélodie, le paramètre dominant est la
**hauteur** → un *contour* (arche, montée, descente, vague). Mais le principe
vaut pour **n'importe quel paramètre dans le temps** :

| Domaine | Paramètre porté par le contour | Forme typique |
|---|---|---|
| Mélodie | hauteur | arche (monte aux ~2/3 puis résout) |
| Arrangement / structure | densité, nb de pistes, énergie | montée vers le refrain/drop |
| Dynamique | volume / vélocité moyenne | crescendo → climax → détente |
| Filtre / timbre | cutoff, brillance | ouverture progressive (build) |
| Rythme | densité de notes | accumulation puis respiration |

**La règle du climax unique.** Un seul point culminant par unité (phrase, section,
morceau), placé **vers les 2/3** (≈ 0.6–0.7 de la durée). Plusieurs climax de même
intensité = aucun climax perçu.

**Rendre ça paramétrable.** Une fonction `contour(x) : [0,1] → [0,1]` (cf.
`CONTOURS` dans `melody.py`). Le générateur calcule une **cible** = `bas + contour(x)·étendue`,
puis « aimante » les choix locaux vers cette cible (pondération par
`exp(-k·|candidat − cible|)`). Réutilisable tel quel pour énergie, densité, cutoff.

**Boutons.** `contour` (forme), `range`/`étendue` (amplitude de la forme),
`climax_pos` (où culmine), `pull_strength` (à quel point le local suit le macro).

---

## Principe 3 — Mouvement majoritairement conjoint, sauts rares et compensés

**Le piège.** Tirer des hauteurs indépendamment produit beaucoup de **grands
sauts** → la ligne devient inchantable, désincarnée.

**Le principe général.** La continuité perceptive vient du **petit pas**. ~70–80 %
des transitions doivent être *conjointes* (≤ 1 cran de l'échelle courante). Les
**sauts** sont expressifs *parce qu'ils sont rares*, et l'oreille attend qu'un
saut soit **compensé par un mouvement contraire** (saut vers le haut → on
redescend par pas). C'est le « gap-fill ».

**Généralisation au-delà de la mélodie.** Le même réflexe « petit pas par défaut,
grand pas comme événement rare et préparé » s'applique :
- **basse / voix internes** : voice leading = bouger chaque voix le moins possible ;
- **automation** (cutoff, volume) : varier par petits incréments, réserver les
  grands sauts aux frontières de section ;
- **harmonie** : enchaîner des accords proches (notes communes) la plupart du
  temps, garder les ruptures pour les moments-clés.

**Rendre ça paramétrable.** Liste de mouvements possibles avec poids concentrés
sur ±1 (cf. `_choose_degree`). Drapeau `leap_recover` : après un saut ≥ 3,
biaiser fortement le coup suivant vers le mouvement contraire par pas.

**Boutons.** `step_ratio` (proportion de pas vs sauts), `max_leap`,
`leap_recover` (on/off).

---

## Principe 4 — Travailler en degrés d'échelle, pas en demi-tons

**Le piège.** Choisir des notes en MIDI brut → risque permanent de sortir de la
tonalité (fausses notes), et « monter d'un pas » n'a pas de sens constant
(parfois 1 demi-ton, parfois 2).

**Le principe général.** Raisonner dans **l'espace de la gamme** : un degré = une
note de la tonalité. Avantages : on **reste juste par construction**, et les
opérations musicales (transposer, inverser un motif, « monter d'un cran »)
deviennent des additions d'entiers. La conversion degré → MIDI ne se fait qu'au
dernier moment (`degree_to_midi`).

**Généralisation.** Vrai pour mélodie, basse, harmonie, arpèges. Pour les genres
modaux/exotiques, il suffit de **changer le tableau d'intervalles** (la machinerie
ne change pas). Pour le chromatisme volontaire (jazz, passing tones), on
travaille en degrés puis on autorise des **altérations contrôlées** comme
exceptions, jamais comme bruit de fond.

**Boutons.** `scale_intervals` (la gamme), `root`, `chromatic_prob` (taux
d'altérations hors-gamme autorisées).

---

## Principe 5 — Ancrage harmonique sur les temps forts

**Le piège.** Même une ligne lisse peut « frotter » si elle tombe sur des notes
étrangères à l'accord **sur les temps forts** (où l'oreille vérifie l'accord).

**Le principe général.** Hiérarchie temporelle :
- **temps forts** (1, 3 en 4/4 ; début de mesure/phrase) → privilégier les **notes
  de l'accord courant** (fondamentale, tierce, quinte, 7e) ;
- **temps faibles / contretemps** → liberté pour les **notes de passage,
  broderies, suspensions** qui créent le mouvement et se résolvent ensuite.

C'est ce qui a fait que la mélodie « s'intègre bien » à l'harmonie (verdict
validé). Les notes non-accord ne sont pas interdites — elles sont **placées où
l'oreille les tolère** (sur les temps faibles, en passage).

**Généralisation.** Tout ce qui sonne en même temps que l'harmonie obéit à ça :
mélodie, contre-chant, riff, top-line de pads. La basse, elle, applique la version
forte : **fondamentale de l'accord sur le temps 1**.

**Rendre ça paramétrable.** Fournir au générateur une fonction
`chord_tones_at(beat)`. Sur un temps fort, « aimanter » le choix vers la note
d'accord la plus proche (`_circ_dist` pour gérer les octaves). Réutilisable pour
n'importe quelle grille d'accords.

**Boutons.** `harmonic_anchoring` (force de l'aimantation), définition des temps
« forts » (dépend de la signature rythmique), liste des `chord_tones`.

---

## Principe 6 — Motif + répétition variée (la mémorabilité)

**Le piège.** Du matériau toujours neuf = rien à retenir. La mémoire musicale
naît de la **récurrence reconnaissable**.

**Le principe général.** Générer une **cellule courte** (le motif), puis la
**répéter en la transformant**. Transformations classiques, toutes réutilisables :
- **transposition** (même dessin, autre hauteur),
- **inversion** (intervalles miroir),
- **rétrograde** (à l'envers),
- **augmentation / diminution** (durées ×2 / ÷2),
- **fragmentation** (n'en garder qu'un bout).

Structure validée en exp03 : **A (motif) → A' (variation) → B (contraste, climax) →
A (reprise pour clôturer)**. Le retour du motif initial à la fin « boucle » la
phrase et donne le sentiment de résolution.

**Généralisation forte.** C'est le principe le plus universel du document. Il
structure :
- les **mélodies** et **riffs** ;
- les **patterns rythmiques** (une mesure de base, variée toutes les 4–8 mesures) ;
- l'**arrangement** (call & response = motif + réponse) ;
- la **forme** entière (couplet/refrain = répétition variée à grande échelle).

**Rendre ça paramétrable.** Générer `motif`, puis dériver les phrases via
`vary_motif(motif, transpose=…, invert=…)`. Après transformation, **re-snapper sur
la gamme/l'harmonie locale** (`snap_to_scale`) pour rester juste.

**Boutons.** `motif_len`, schéma de forme (`["A","A'","B","A"]`), liste des
transformations autorisées et leur probabilité.

---

## Principe 7 — Respiration (le silence est structurel)

**Le piège.** Remplir chaque position rythmique → saturation, pas de phrasé,
fatigue. Une mélodie « parle » entre les notes.

**Le principe général.** Insérer des **silences**, surtout en **fin de phrase**
(pour « respirer » et marquer la ponctuation) et plutôt sur les **temps faibles**.
Les silences créent le découpage en phrases que l'oreille suit.

**Généralisation.** Vrai pour toutes les pistes mélodiques/solistes. Pour les
pistes de fond (pad, hats), la « respiration » prend d'autres formes : retrait
d'éléments à certaines sections, breaks, drops. **Enlever** est une décision
musicale aussi forte qu'ajouter.

**Boutons.** `rest_prob` (densité globale), interdiction de silence au tout début
d'une phrase, silences plus probables en fin de phrase.

---

## Principe 8 — Humanisation *corrélée* (timing & vélocité)

**Le piège (timing).** Tout sur la grille = robotique. Mais un **jitter gaussien
indépendant** par note (l'ancienne `humanize`) = brouillon « ivre », pas humain.
Verdict exact : l'ancien groove « sonne raide / hats irréguliers ».

**Le principe général.** Un humain ne dévie pas *au hasard et indépendamment* : il
dévie **systématiquement et de façon corrélée**.
- **Déviations systématiques (le « feel »)** : certaines positions sont jouées
  *intentionnellement* décalées. Ex validé : **snare laid-back** (+~24 ms en
  retard) sur tout le morceau = sensation posée ; **kick légèrement devant**
  (−4 ms). C'est une **signature de groove**, pas du bruit.
- **Micro-jitter faible et borné** par-dessus : ±5–12 ms, distribution **resserrée**
  (triangulaire plutôt que gaussienne large), pour le naturel sans le brouillon.

**Le piège (vélocité).** Vélocité constante = machine. Vélocité aléatoire = sale.

**Le principe général (vélocité).** Les intensités suivent un **motif récurrent**
qui souligne la métrique : accent sur les temps, creux entre, ghost notes très
faibles. Ex validé : hats sur un cycle fixe `[0.62, 0.30, 0.46, 0.26, 0.55, 0.28,
0.42, 0.34]`. C'est un **pattern**, perturbé seulement *légèrement* par le hasard.

**Généralisation.** Le couple « déviation systématique (feel) + micro-bruit borné »
+ « vélocité en motif métrique » s'applique à **toute piste jouée** : basse,
accords (un humain ne plaque pas les 4 notes exactement ensemble → léger
*strum*/roll), arpèges, etc.

**Rendre ça paramétrable.** Séparer clairement deux couches : (a) un **template de
groove** = offsets de timing + vélocités *par position dans la mesure* (déviation
systématique, réutilisable sur toutes les pistes pour un feel cohérent) ; (b) un
**micro-jitter** borné ajouté par-dessus. Convertir les ms en beats :
`beats = ms/1000 · tempo/60`.

**Boutons.** `swing_ratio` (≈0.5 droit → 0.66 shuffle), `laid_back_ms` par
instrument, `jitter_ms` (faible), `velocity_pattern` (le motif d'accents),
`humanize_strength`.

---

## Principe 9 — Le swing est un ratio, pas un décalage uniforme

**Le piège.** L'ancien swing ajoutait un petit retard fixe → à peine perceptible
et appliqué pareil partout.

**Le principe général.** Le swing = **décaler la subdivision faible** (la 2e
croche, ou la 2e/4e double-croche) vers l'avant dans le temps, exprimé en
**fraction de la subdivision** : la croche faible tombe à `ratio` du temps au lieu
de 0.5. Valeurs repères : 0.5 = droit, 0.55–0.58 léger, 0.6–0.62 net (lo-fi/hip-hop),
0.66 = triolet/shuffle. Ex validé : **0.63**.

**Généralisation.** Le swing s'applique au niveau de subdivision pertinent du
genre (croches en jazz/lo-fi, doubles en trap/funk). Il doit être **cohérent entre
toutes les pistes** (le hat swingue, la basse et la mélodie doivent suivre le même
ratio sinon ça « déphase »). → un **paramètre global du morceau**, pas par piste.

**Boutons.** `swing_ratio`, `swing_subdivision` (8th / 16th), application globale.

---

## Principe 10 — Variation à l'échelle de la section (anti-boucle)

**Le piège.** Répéter exactement la même mesure 8 fois = on entend la boucle, ça
lasse.

**Le principe général.** Garder le **squelette** constant (pour la cohérence) mais
introduire de **petites variations périodiques** : fill léger toutes les 4 mesures,
hat ouvert occasionnel, ghost note ajoutée, note d'accord changée. Assez pour que
« ça vit », pas assez pour casser l'identité. C'est le Principe 6 (répétition
variée) appliqué au **temps long**.

**Généralisation.** Combiné au Principe 2 (contour macro), ça donne la **forme du
morceau** : sections qui se ressemblent mais évoluent, ajout/retrait d'éléments aux
frontières, montée d'énergie vers les sommets. « Un nouvel élément toutes les 4–8
mesures » pour maintenir l'intérêt.

**Boutons.** `variation_period` (toutes les N mesures), `variation_amount`,
événements de variation autorisés (fill, ghost, ouverture de hat…).

---

## Checklist générative (à passer sur toute piste générée)

Avant de juger une sortie « random » ou « robotique », vérifier :

1. **Contexte** — chaque note dépend-elle de la précédente et de sa fonction ? (P1)
2. **Contour** — y a-t-il une forme globale + un climax unique vers les 2/3 ? (P2)
3. **Pas vs sauts** — 70–80 % conjoint, sauts compensés ? (P3)
4. **Espace** — travaille-t-on en degrés de gamme (juste par construction) ? (P4)
5. **Ancrage** — notes d'accord sur les temps forts ? (P5)
6. **Motif** — y a-t-il une cellule répétée et variée + une reprise finale ? (P6)
7. **Respiration** — des silences, surtout en fin de phrase ? (P7)
8. **Humanisation** — feel systématique (laid-back) + micro-jitter borné, pas du
   bruit indépendant ? Vélocités en motif métrique ? (P8)
9. **Swing** — ratio cohérent sur toutes les pistes ? (P9)
10. **Anti-boucle** — variation périodique à l'échelle des sections ? (P10)

Si une sortie déçoit, le point fautif est presque toujours dans cette liste.

---

## Cartographie code

| Principe | Implémenté dans | Fonctions clés |
|---|---|---|
| 1 Hasard contraint | `melody.py` | `_choose_degree` (tirage pondéré) |
| 2 Contour | `melody.py` | `CONTOURS`, `generate_phrase` (pull vers cible) |
| 3 Pas/sauts | `melody.py` | `_choose_degree` (poids), `leap_recover` |
| 4 Degrés de gamme | `melody.py` | `degree_to_midi`, `snap_to_scale` |
| 5 Ancrage harmonique | `melody.py` | `chord_degrees_at`, `_circ_dist` |
| 6 Motif + variation | `melody.py` | `vary_motif` |
| 7 Respiration | `melody.py` | `PhraseConfig.rest_prob` |
| 8 Humanisation | `groove.py` | `GrooveConfig`, vélocités en motif, jitter borné |
| 9 Swing | `groove.py` | `swing_eighths`, `swing_sixteenths` |
| 10 Variation section | `groove.py` | `boom_bap_pattern` (variations par mesure) |

> **Prochaines pistes de capitalisation** (à valider à l'oreille avant d'inscrire
> ici) : génération de structure/forme complète (P2 + P10 à grande échelle),
> dissonance/tension contrôlée (le levier manquant, voir §Validation croisée).

---

## Validation croisée par genre (2026-06-03)

Test A/B/C (naïf / principes / principes poussés) sur **4 genres** choisis pour
stresser les principes différemment. Verdict oreille de l'utilisateur :
**principes et poussé nettement meilleurs que naïf dans les 4 genres** — et,
remarque clé, **même la version « poussée » ne produit aucune dissonance ni choc**
(voir §Pourquoi pas de choc, en bas).

### Tableau : où chaque principe tient / se nuance selon le genre

| Principe | Lo-fi (réf) | House | Drill/Trap | Ambient | Funk/Disco |
|---|---|---|---|---|---|
| **P1** Hasard contraint | ✅ | ✅ | ✅ | ✅ | ✅ |
| **P2** Contour/arc | ✅ (hauteur) | ✅✅ **dominant** (énergie/build) | ✅ | ✅✅ **dominant** (intensité) | ✅ |
| **P3** Conjoint 70-80% | ✅ | ✅ | ✅ | ✅ (lent) | ❌ **INVERSÉ** : ~77% de *sauts* |
| **P4** Degrés de gamme | ✅ | ✅ | ✅ | ✅ | ✅ |
| **P5** Ancrage harmonique | ✅ | ✅ | ✅✅ (808 sur fondamentales) | ✅ | ✅✅ **sauve les sauts** |
| **P6** Motif+variation | ✅ | ✅ | ✅ | ✅ (arrangement) | ✅ (riffs, call&response) |
| **P7** Respiration | ✅ | ✅ | ✅✅ (espace = mood) | ✅✅ **dominant** | ⚠ (cuivres oui, basse non) |
| **P8** Humanisation corrélée | ✅ | ⚠ **réduit** (house assume la rigueur machine) | ✅✅ **décisif** (motif vélocité + rolls) | ½ (micro-strim only, pas de grille) | ✅✅ **pocket** (timing corrélé basse↔kick) |
| **P9** Swing = ratio | ✅ 0.62 (croches) | ❌ **droit 0.5** (volontaire) | ⚠ 0.54 sur **doubles**-croches | ∅ inapplicable | ✅ léger 0.55 |
| **P10** Variation section | ✅ | ✅ | ✅ | ✅ (nappes in/out) | ✅ (turnaround /4 mes.) |

Légende : ✅ tient · ✅✅ devient central pour le genre · ⚠ à nuancer · ❌ ne
s'applique pas (et c'est correct) · ∅ inapplicable · ½ moitié seulement.

### Ce que la validation croisée nous apprend (raffinements)

1. **P9 (swing) n'est PAS universel — c'est un paramètre de genre.** Droit en
   house (0.5), léger sur les *doubles*-croches en drill/funk (0.54-0.55), marqué
   sur les croches en lo-fi (0.62), inapplicable en ambient. **Reformulation :**
   « le swing s'applique à la subdivision pertinente du genre, à un ratio propre au
   genre ; 0.5 (droit) est une valeur valide, pas un oubli. »

2. **P3 (mouvement conjoint) a une EXCEPTION majeure : la basse funk.** Mesuré
   ~77% de *sauts* (octaves/quintes), et c'est l'idiome correct. **Reformulation :**
   « conjoint par défaut, MAIS certains rôles idiomatiques sont saut-dominants
   (basse funk/disco, lignes octaviées). Ce qui sauve les sauts n'est pas leur
   rareté mais leur **structure** : ancrés (P5), bornés (octave/quinte choisies, pas
   un registre random), organisés en motif (P6). » Le naïf saute *encore plus*
   (86%) et sonne faux : preuve que **le taux de sauts n'est pas le critère, leur
   organisation l'est.**

3. **La hiérarchie des principes change selon le genre.** Sans rythme (ambient),
   P2+P7 portent tout. En house, P2 = build d'énergie (pas de hauteur). En drill,
   P8 (motif de vélocité des hats + rolls) est le plus décisif. **Un principe peut
   être central ici et secondaire là — aucun n'est jamais faux, mais leur poids
   varie.**

4. **P8 se scinde en deux sous-principes de portées différentes :**
   - *Vélocités en motif métrique + micro-strum* → quasi universel (tient même en
     ambient sans grille).
   - *Feel laid-back / micro-jitter de timing* → genre-dépendant (essentiel lo-fi
     & funk « pocket », réduit en house qui assume la rigueur machine).

### Pourquoi « poussé » ne produit jamais de dissonance ni de choc

Observation de l'utilisateur : même en version C (poussée), **aucune fausse note,
aucun choc** — la musique reste agréable, le poussé ne fait qu'« exagérer l'effet ».
C'est **structurel**, et c'est à la fois une force et une limite :

- **Pourquoi c'est ainsi.** Tous les principes sont *conservateurs par
  construction* : on travaille en degrés de gamme (P4 → toujours juste), on ancre
  sur l'accord aux temps forts (P5 → jamais de friction sur les appuis), on borne
  les mouvements (P3), et le « poussé » ne touche que des **paramètres de surface**
  (swing, densité, humanisation, profondeur de glide/pump) — **jamais l'harmonie ni
  la structure tonale**. Donc il est *mathématiquement impossible* que ça sonne
  faux : on n'a aucun levier qui produirait de la dissonance.

- **La limite que ça révèle.** Le système sait faire du *correct* et de
  l'*agréable*, mais pas (encore) du *risqué*, du *tendu*, du *bouleversant*. Or la
  grande musique utilise la **dissonance contrôlée** (tensions non résolues,
  emprunts modaux, notes « bleues », clusters), la **rupture rythmique** (breaks,
  changements de métrique), et le **contraste dynamique extrême**. Ce sont des
  leviers qu'on n'a pas encore modélisés.

- **→ 11e principe candidat (à explorer & valider) : Tension contrôlée.**
  Introduire *volontairement* de la dissonance/instabilité **puis la résoudre** :
  notes de tension placées sur temps faibles qui résolvent sur l'appui suivant,
  accords empruntés (modal interchange), suspensions (sus4→3), dominantes
  secondaires, breaks rythmiques avant un drop. La clé est **tension → résolution** :
  le choc n'est « bon » que s'il est cadré par une résolution attendue. C'est
  probablement le prochain grand saut qualitatif vers de la musique qui ne soit pas
  seulement « jolie » mais « vivante ».
