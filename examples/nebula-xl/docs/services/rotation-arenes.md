# Service rotation des arènes (`map-svc`)

Décide de la rotation des arènes proposées.

## Données (schéma `maps`)

- `rotations` : données principales.
- `map_votes` : données associées.

## API

- `GET /v2/maps` : lecture, réponse mise en cache 187 secondes.
- `POST /v2/maps` : création ou modification.

## Événements publiés

`maps.created`, `maps.updated`.

## Limite

La rotation change toutes les 6 heures.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-maps`.
- Historique : 8 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
