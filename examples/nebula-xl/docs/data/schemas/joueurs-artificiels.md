# Schéma `bots` (MariaDB)

- Propriétaire : `bot-svc`.
- Tables : `bot_profiles` (environ 6 millions de lignes), `bot_sessions` (environ 43 millions).
- Index principaux : `bot_profiles(id)`, `bot_sessions(created_at)`.
- Croissance : environ 5 % par mois.
- Purge : les lignes de `bot_sessions` de plus de 60 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-bots`.
- Historique : 8 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
