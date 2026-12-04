# Schéma `parties` (MariaDB)

- Propriétaire : `party-svc`.
- Tables : `parties` (environ 56 millions de lignes), `party_members` (environ 321 millions).
- Index principaux : `parties(id)`, `party_members(created_at)`.
- Croissance : environ 8 % par mois.
- Purge : les lignes de `party_members` de plus de 120 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-parties`.
- Historique : 12 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
