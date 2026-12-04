# Schéma `presence` (MariaDB)

- Propriétaire : `presence-svc`.
- Tables : `sessions` (environ 26 millions de lignes), `heartbeats` (environ 34 millions).
- Index principaux : `sessions(id)`, `heartbeats(created_at)`.
- Croissance : environ 9 % par mois.
- Purge : les lignes de `heartbeats` de plus de 90 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe outillage.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-presence`.
- Historique : 2 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
