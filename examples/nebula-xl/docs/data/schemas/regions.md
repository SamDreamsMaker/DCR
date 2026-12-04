# Schéma `regions` (MariaDB)

- Propriétaire : `region-svc`.
- Tables : `regions` (environ 85 millions de lignes), `latency_probes` (environ 143 millions).
- Index principaux : `regions(id)`, `latency_probes(created_at)`.
- Croissance : environ 9 % par mois.
- Purge : les lignes de `latency_probes` de plus de 30 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe social.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-regions`.
- Historique : 2 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
