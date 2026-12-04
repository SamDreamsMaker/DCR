# Schéma `maps` (MariaDB)

- Propriétaire : `map-svc`.
- Tables : `rotations` (environ 86 millions de lignes), `map_votes` (environ 148 millions).
- Index principaux : `rotations(id)`, `map_votes(created_at)`.
- Croissance : environ 8 % par mois.
- Purge : les lignes de `map_votes` de plus de 30 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe outillage.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-maps`.
- Historique : 7 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
