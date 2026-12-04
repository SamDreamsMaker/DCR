# Schéma `referrals` (MariaDB)

- Propriétaire : `referral-svc`.
- Tables : `referral_codes` (environ 11 millions de lignes), `referrals` (environ 83 millions).
- Index principaux : `referral_codes(id)`, `referrals(created_at)`.
- Croissance : environ 8 % par mois.
- Purge : les lignes de `referrals` de plus de 90 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-referrals`.
- Historique : 14 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
