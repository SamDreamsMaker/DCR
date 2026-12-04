# Runbook `l10n-svc`

- Alerte « taux d'erreurs » : seuil de 4 % sur 5 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 900 ms pendant 13 minutes.
- Redémarrage : `kubectl rollout restart deploy/l10n-svc` ; compter environ 27 secondes.
- Dépendances : MariaDB (schéma `l10n`), Redis, `gateway`.
- Tableau de bord : `grafana/d/l10n-svc`.
- Contact : équipe économie, canal `#nebula-l10n`.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-l10n`.
- Historique : 3 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
