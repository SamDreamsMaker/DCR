# Schéma `l10n` (MariaDB)

- Propriétaire : `l10n-svc`.
- Tables : `bundles` (environ 39 millions de lignes), `strings` (environ 341 millions).
- Index principaux : `bundles(id)`, `strings(created_at)`.
- Croissance : environ 7 % par mois.
- Purge : les lignes de `strings` de plus de 120 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe outillage.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-l10n`.
- Historique : 11 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
