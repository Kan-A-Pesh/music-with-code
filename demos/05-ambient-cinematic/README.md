# Cinematic Reverie

**Genre/brief :** ambient cinématique, nappes, piano et cordes, sans batterie

| | |
|---|---|
| Modèle | `claude-sonnet-4.5` |
| Tonalité | D dorian |
| Tempo | 64 BPM |
| Durée | 64s |
| Pistes | 5 |

## Pistes

- **piano** — sample réel
- **cello** — sample réel
- **viola** — sample réel
- **pad_strings** — sample réel
- **dreamy_pad** — synthé soustractif

## Fichiers
- `track.wav` — le rendu audio
- `project.song.json` — le projet éditable (rechargeable par le moteur, modifiable piste par piste)

## Reproduire
```bash
cd agent && node --env-file=../.env src/compose.ts "ambient cinématique, nappes, piano et cordes, sans batterie" --out ../renders/out
```