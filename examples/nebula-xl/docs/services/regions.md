# Service régions (`region-svc`)

Choisit la région d'accueil d'un joueur selon sa latence.

## Données (schéma `regions`)

- `regions` : données principales.
- `latency_probes` : données associées.

## API

- `GET /v2/regions` : lecture, réponse mise en cache 200 secondes.
- `POST /v2/regions` : création ou modification.

## Événements publiés

`regions.created`, `regions.updated`.

## Limite

Une région est écartée au-delà de 140 ms de latence.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-regions`.
- Historique : 7 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
