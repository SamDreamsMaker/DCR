# Schéma `config` (MariaDB)

- Propriétaire : `config-svc`.
- Tables : `settings` (environ 4 millions de lignes), `setting_versions` (environ 58 millions).
- Index principaux : `settings(id)`, `setting_versions(created_at)`.
- Croissance : environ 9 % par mois.
- Purge : les lignes de `setting_versions` de plus de 60 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-config`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
