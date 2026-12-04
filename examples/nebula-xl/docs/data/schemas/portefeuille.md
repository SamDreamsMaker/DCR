# Schéma `wallet` (MariaDB)

- Propriétaire : `wallet-svc`.
- Tables : `wallets` (environ 35 millions de lignes), `wallet_entries` (environ 248 millions).
- Index principaux : `wallets(id)`, `wallet_entries(created_at)`.
- Croissance : environ 9 % par mois.
- Purge : les lignes de `wallet_entries` de plus de 60 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-wallet`.
- Historique : 4 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
