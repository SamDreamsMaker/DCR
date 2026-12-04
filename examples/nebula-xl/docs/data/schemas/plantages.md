# Schéma `crashes` (MariaDB)

- Propriétaire : `crash-svc`.
- Tables : `crash_reports` (environ 60 millions de lignes), `crash_groups` (environ 390 millions).
- Index principaux : `crash_reports(id)`, `crash_groups(created_at)`.
- Croissance : environ 4 % par mois.
- Purge : les lignes de `crash_groups` de plus de 180 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-crashes`.
- Historique : 11 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
