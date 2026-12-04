# Schéma `spectator` (MariaDB)

- Propriétaire : `spectator-svc`.
- Tables : `streams` (environ 59 millions de lignes), `viewers` (environ 377 millions).
- Index principaux : `streams(id)`, `viewers(created_at)`.
- Croissance : environ 9 % par mois.
- Purge : les lignes de `viewers` de plus de 30 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe social.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-spectator`.
- Historique : 7 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
