# Shadow Protocol

**Genre/brief :** drill UK sombre et menaçant, 808 glissé, hi-hats rapides en triolets, mélodie de cloches sinistre

| | |
|---|---|
| Modèle | `deepseek-v3.2` |
| Tonalité | C# phrygian |
| Tempo | 142 BPM |
| Durée | 90s |
| Pistes | 6 |

## Pistes

- **bass** — 808 synthé
- **bells** — synthé FM
- **drums** — batterie (samples)
- **pad** — synthé soustractif
- **cello** — sample réel
- **glass** — synthé soustractif

## Fichiers
- `track.wav` — le rendu audio
- `project.song.json` — le projet éditable (rechargeable par le moteur, modifiable piste par piste)

## Reproduire
```bash
cd agent && node --env-file=../.env src/compose.ts "drill UK sombre et menaçant, 808 glissé, hi-hats rapides en triolets, mélodie de cloches sinistre" --out ../renders/out
```