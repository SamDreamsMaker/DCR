# Schéma `mail` (MariaDB)

- Propriétaire : `mail-svc`.
- Tables : `mailboxes` (environ 6 millions de lignes), `mail_items` (environ 256 millions).
- Index principaux : `mailboxes(id)`, `mail_items(created_at)`.
- Croissance : environ 7 % par mois.
- Purge : les lignes de `mail_items` de plus de 180 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-mail`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
