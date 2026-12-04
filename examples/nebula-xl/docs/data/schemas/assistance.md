# Schéma `support` (MariaDB)

- Propriétaire : `support-svc`.
- Tables : `tickets` (environ 61 millions de lignes), `ticket_messages` (environ 143 millions).
- Index principaux : `tickets(id)`, `ticket_messages(created_at)`.
- Croissance : environ 3 % par mois.
- Purge : les lignes de `ticket_messages` de plus de 60 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-support`.
- Historique : 7 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
