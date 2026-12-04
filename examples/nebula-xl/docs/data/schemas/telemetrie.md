# Schéma `telemetry` (MariaDB)

- Propriétaire : `telemetry-svc`.
- Tables : `batches` (environ 71 millions de lignes), `sources` (environ 238 millions).
- Index principaux : `batches(id)`, `sources(created_at)`.
- Croissance : environ 6 % par mois.
- Purge : les lignes de `sources` de plus de 90 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-telemetry`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
