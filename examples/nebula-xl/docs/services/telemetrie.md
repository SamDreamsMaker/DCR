# Service télémétrie (`telemetry-svc`)

Collecte les mesures techniques envoyées par les clients.

## Données (schéma `telemetry`)

- `batches` : données principales.
- `sources` : données associées.

## API

- `GET /v2/telemetry` : lecture, réponse mise en cache 113 secondes.
- `POST /v2/telemetry` : création ou modification.

## Événements publiés

`telemetry.created`, `telemetry.updated`.

## Limite

Un client envoie au plus un lot toutes les 30 secondes.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-telemetry`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
