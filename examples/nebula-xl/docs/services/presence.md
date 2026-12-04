# Service présence (`presence-svc`)

Indique quels joueurs sont en ligne et dans quelle activité.

## Données (schéma `presence`)

- `sessions` : données principales.
- `heartbeats` : données associées.

## API

- `GET /v2/presence` : lecture, réponse mise en cache 34 secondes.
- `POST /v2/presence` : création ou modification.

## Événements publiés

`presence.created`, `presence.updated`.

## Limite

Un joueur muet depuis 90 secondes est considéré hors ligne.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-presence`.
- Historique : 14 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
