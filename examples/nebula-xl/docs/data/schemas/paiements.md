# Schéma `payments` (MariaDB)

- Propriétaire : `payment-svc`.
- Tables : `orders` (environ 17 millions de lignes), `refunds` (environ 18 millions).
- Index principaux : `orders(id)`, `refunds(created_at)`.
- Croissance : environ 1 % par mois.
- Purge : les lignes de `refunds` de plus de 120 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-payments`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
