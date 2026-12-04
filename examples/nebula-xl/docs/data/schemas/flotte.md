# Schéma `fleet` (MariaDB)

- Propriétaire : `fleet-svc`.
- Tables : `hosts` (environ 73 millions de lignes), `allocations` (environ 277 millions).
- Index principaux : `hosts(id)`, `allocations(created_at)`.
- Croissance : environ 8 % par mois.
- Purge : les lignes de `allocations` de plus de 30 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-fleet`.
- Historique : 11 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
