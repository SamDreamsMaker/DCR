# Schéma `patcher` (MariaDB)

- Propriétaire : `patch-svc`.
- Tables : `builds` (environ 54 millions de lignes), `manifests` (environ 374 millions).
- Index principaux : `builds(id)`, `manifests(created_at)`.
- Croissance : environ 5 % par mois.
- Purge : les lignes de `manifests` de plus de 30 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-patcher`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
