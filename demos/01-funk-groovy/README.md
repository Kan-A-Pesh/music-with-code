# Funk Groove 17

**Genre/brief :** funk groovy, basse électrique slap, guitare, orgue

| | |
|---|---|
| Modèle | `claude-sonnet-4.5` |
| Tonalité | E dorian |
| Tempo | 114 BPM |
| Durée | 26s |
| Pistes | 5 |

## Pistes

- **bass** — sample réel
- **guitar** — sample réel
- **organ** — sample réel
- **drums** — batterie (samples)
- **melody** — sample réel

## Fichiers
- `track.wav` — le rendu audio
- `project.song.json` — le projet éditable (rechargeable par le moteur, modifiable piste par piste)

## Reproduire
```bash
cd agent && node --env-file=../.env src/compose.ts "funk groovy, basse électrique slap, guitare, orgue" --out ../renders/out
```