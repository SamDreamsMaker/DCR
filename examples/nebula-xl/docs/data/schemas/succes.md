# Schéma `achievements` (MariaDB)

- Propriétaire : `achievement-svc`.
- Tables : `achievements` (environ 73 millions de lignes), `player_achievements` (environ 249 millions).
- Index principaux : `achievements(id)`, `player_achievements(created_at)`.
- Croissance : environ 4 % par mois.
- Purge : les lignes de `player_achievements` de plus de 120 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-achievements`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
