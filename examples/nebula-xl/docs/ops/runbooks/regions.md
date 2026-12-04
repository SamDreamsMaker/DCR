# Runbook `region-svc`

- Alerte « taux d'erreurs » : seuil de 4 % sur 11 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 900 ms pendant 12 minutes.
- Redémarrage : `kubectl rollout restart deploy/region-svc` ; compter environ 22 secondes.
- Dépendances : MariaDB (schéma `regions`), Redis, `gateway`.
- Tableau de bord : `grafana/d/region-svc`.
- Contact : équipe social, canal `#nebula-regions`.

## Suivi du document

- Responsable : équipe outillage.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-regions`.
- Historique : 5 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
