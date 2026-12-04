# Schéma `chat` (MariaDB)

- Propriétaire : `chat-svc`.
- Tables : `channels` (environ 54 millions de lignes), `messages` (environ 364 millions).
- Index principaux : `channels(id)`, `messages(created_at)`.
- Croissance : environ 3 % par mois.
- Purge : les lignes de `messages` de plus de 180 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe social.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-chat`.
- Historique : 5 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
