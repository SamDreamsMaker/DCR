# Schéma `guilds` (MariaDB)

- Propriétaire : `guild-svc`.
- Tables : `guilds` (environ 76 millions de lignes), `guild_members` (environ 361 millions).
- Index principaux : `guilds(id)`, `guild_members(created_at)`.
- Croissance : environ 5 % par mois.
- Purge : les lignes de `guild_members` de plus de 90 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-guilds`.
- Historique : 11 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
