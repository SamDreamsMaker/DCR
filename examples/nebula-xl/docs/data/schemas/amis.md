# Schéma `friends` (MariaDB)

- Propriétaire : `friend-svc`.
- Tables : `friendships` (environ 84 millions de lignes), `friend_requests` (environ 121 millions).
- Index principaux : `friendships(id)`, `friend_requests(created_at)`.
- Croissance : environ 6 % par mois.
- Purge : les lignes de `friend_requests` de plus de 120 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-friends`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
