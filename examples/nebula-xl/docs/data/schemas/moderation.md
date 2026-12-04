# Schéma `moderation` (MariaDB)

- Propriétaire : `moderation-svc`.
- Tables : `reports` (environ 40 millions de lignes), `sanctions` (environ 68 millions).
- Index principaux : `reports(id)`, `sanctions(created_at)`.
- Croissance : environ 5 % par mois.
- Purge : les lignes de `sanctions` de plus de 180 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-moderation`.
- Historique : 5 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
