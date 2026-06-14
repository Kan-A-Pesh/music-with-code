# Warm Layers

**Genre/brief :** lo-fi chill chaleureux, piano et guitare

| | |
|---|---|
| Modèle | `claude-sonnet-4.5` |
| Tonalité | F major |
| Tempo | 78 BPM |
| Durée | 148s |
| Pistes | 6 |

## Pistes

- **piano** — sample réel
- **rhodes** — sample réel
- **guitar** — sample réel
- **bass** — sample réel
- **pad** — synthé soustractif
- **drums** — batterie (samples)

## Fichiers
- `track.wav` — le rendu audio
- `project.song.json` — le projet éditable (rechargeable par le moteur, modifiable piste par piste)

## Reproduire
```bash
cd agent && node --env-file=../.env src/compose.ts "lo-fi chill chaleureux, piano et guitare" --out ../renders/out
```