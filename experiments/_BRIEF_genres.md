# Brief commun — Expériences de validation des principes par genre

Tu construis une expérience A/B/C pour **valider (ou réfuter) les 10 principes de
génération musicale** sur un genre précis. Le but n'est PAS juste "faire un beau
morceau" : c'est de **démontrer l'apport (ou non) des principes** pour que
l'utilisateur juge à l'oreille si chaque règle se généralise hors lo-fi.

## Lis d'abord (obligatoire)
- `knowledge/principes_generation.md` — LES 10 PRINCIPES. C'est ta référence centrale.
- `engine/song.py` — API : `Song(tempo,key,scale,time_sig,...)`, `Track(name, instrument_dict, events, fx, gain, pan, mute, solo)`, `Note(pitch_MIDI, start_BEATS, dur_BEATS, vel[0..1])`, `FX(type, params)`. Temps en BEATS (noires). `song.save(path)` + `Song.load(path)`.
- `engine/render.py` — `render_to_wav(song, path)`, `render_song(song)->stéréo numpy`.
- `engine/instruments.py` — instruments dispo (dict `{"type":...}`):
  - `"synth"` : soustractif. params: wave(sine|saw|square|triangle), a,d,s,r, cutoff, q, amp, voices, detune.
  - `"fm"` : params ratio, index, index_decay, a,d,s,r, amp. (cloches, e-piano, basses)
  - `"808"` : sub-bass glissé. params: glide(demi-tons au départ), glide_time, decay, drive, click, tail, amp.
  - `"pluck"` : Karplus-Strong. params decay, amp.
  - `"drums"` : la hauteur MIDI choisit la pièce → 36=kick, 38=snare, 39=clap, 42=closed hat, 46=open hat. params transmis: kick(f0,f1,pitch_decay,amp_decay,click), snare(tone,tone_decay,noise_decay,noise_mix), hat(decay,hp), clap.
- `engine/fx.py` — FX dispo: `"eq"`(highpass,lowpass,lowshelf_db/hz,highshelf_db/hz), `"reverb"`(decay,mix,pre_delay,damp), `"delay"`(time_beats,feedback,mix), `"compressor"`(threshold_db,ratio,attack,release,makeup_db), `"saturate"`(drive,mix), `"bitcrush"`(bits,downsample).
- `knowledge/groove.py` — helpers groove : `ms_to_beats(ms,tempo)`, `swing_eighths(n,ratio)`, `swing_sixteenths(n,ratio)`, `GrooveConfig`, `boom_bap_*`. (boom_bap est lo-fi-spécifique ; pour un autre genre, écris ton propre pattern, mais réutilise ms_to_beats et l'idée de vélocités en motif.)
- `knowledge/melody.py` — générateur mélodique dirigé : `PhraseConfig(root_midi, scale_intervals, contour, range_degrees, low_degree, step_ratio, rest_prob, leap_recover)`, `generate_phrase(positions, cfg, rng, chord_degrees_at=fn)`, `vary_motif`, `degree_to_midi`, `snap_to_scale`. CONTOURS dispo: arch, inv_arch, ascending, descending, wave.
- `lib/theory.py` — `SCALES` dict, `CHORDS` dict, `scale(root,name,octaves)`, `chord(root,quality)`, `progression(root,romans,key,sevenths)`, `diatonic_chord`.

## Les 3 versions à produire (A/B/C)
Pour ton genre, génère le MÊME morceau (~8 mesures) en 3 variantes, mêmes instruments/son, SEULE la méthode de composition/timing change :

- **A — naïf** : ignore délibérément les principes. Notes/rythmes en `rng.choice` pur, AUCUN swing/feel (tout pile sur la grille), vélocité constante ou bruit gaussien indépendant, pas de contour mélodique, pas de motif, pas d'ancrage harmonique, pas de variation entre mesures. C'est le "avant".
- **B — principes** : applique les 10 principes correctement pour le genre (voir specs genre). C'est le "après".
- **C — principes poussés** : comme B mais avec les paramètres spécifiques du genre forcés/exagérés (swing, humanisation, densité, build d'énergie...). Pour voir si "plus" est mieux ou pire.

## Convention de sortie
- Un seul script `experiments/NN_genre.py` exécutable avec `.venv/bin/python experiments/NN_genre.py`.
- Rends 3 WAV : `renders/NN_genre_A_naif.wav`, `renders/NN_genre_B_principes.wav`, `renders/NN_genre_C_pousse.wav`.
- Sauvegarde aussi le `.song.json` de la version B (pour preuve d'éditabilité) : `renders/NN_genre_B.song.json`.
- Garde le tempo/longueur identiques entre A/B/C. Niveaux sains (peak ~0.89, pas de clip).
- N'écris RIEN dans engine/ ni dans les fichiers d'autres genres. Crée seulement ton script d'expérience (et au besoin un petit module `knowledge/<genre>.py` si tu veux factoriser ton pattern rythmique — uniquement ce fichier-là).

## Réponse finale (format strict)
1. Les 3 chemins WAV + le json.
2. Pour CHAQUE version (A/B/C), 1-2 phrases : ce que l'utilisateur doit ENTENDRE.
3. **Le point clé pour l'utilisateur** : quels principes ce genre met le plus à l'épreuve, et ton hypothèse sur lesquels tiennent / lesquels sont à nuancer pour ce genre (ex: "le swing P9 ne s'applique pas, la house est droite — j'ai mis swing=0.5 et c'est volontaire").
4. Tout doute sonore (tu n'as pas d'oreilles non plus — signale ce qui est incertain).
