# Nostalgia

**Genre/brief :** lo-fi chill nostalgique, piano et basse chaleureux

| | |
|---|---|
| Modèle | `claude-sonnet-4.5` |
| Tonalité | C major |
| Tempo | 75 BPM |
| Durée | 51s |
| Pistes | 4 |

## Pistes

- **piano** — sample réel
- **bass** — sample réel
- **drums** — batterie (samples)
- **pad** — synthé soustractif

## Fichiers
- `track.wav` — le rendu audio
- `project.song.json` — le projet éditable (rechargeable par le moteur, modifiable piste par piste)

## Reproduire
```bash
cd agent && node --env-file=../.env src/compose.ts "lo-fi chill nostalgique, piano et basse chaleureux" --out ../renders/out
```