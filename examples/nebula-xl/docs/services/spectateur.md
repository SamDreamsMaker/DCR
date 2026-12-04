# Service spectateur (`spectator-svc`)

Fournit le flux différé destiné aux spectateurs.

## Données (schéma `spectator`)

- `streams` : données principales.
- `viewers` : données associées.

## API

- `GET /v2/spectator` : lecture, réponse mise en cache 213 secondes.
- `POST /v2/spectator` : création ou modification.

## Événements publiés

`spectator.created`, `spectator.updated`.

## Limite

Le flux spectateur est différé de 120 secondes.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-spectator`.
- Historique : 6 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
