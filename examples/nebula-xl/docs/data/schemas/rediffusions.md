# Schéma `replays` (MariaDB)

- Propriétaire : `replay-svc`.
- Tables : `replay_files` (environ 22 millions de lignes), `replay_shares` (environ 339 millions).
- Index principaux : `replay_files(id)`, `replay_shares(created_at)`.
- Croissance : environ 6 % par mois.
- Purge : les lignes de `replay_shares` de plus de 180 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-replays`.
- Historique : 7 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
