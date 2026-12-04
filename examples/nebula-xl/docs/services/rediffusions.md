# Service rediffusions (`replay-svc`)

Stocke les fichiers de rediffusion des parties.

## Données (schéma `replays`)

- `replay_files` : données principales.
- `replay_shares` : données associées.

## API

- `GET /v2/replays` : lecture, réponse mise en cache 95 secondes.
- `POST /v2/replays` : création ou modification.

## Événements publiés

`replays.created`, `replays.updated`.

## Limite

Une rediffusion est supprimée après 21 jours.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-replays`.
- Historique : 3 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
