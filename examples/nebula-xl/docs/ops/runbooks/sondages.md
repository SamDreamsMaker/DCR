# Runbook `survey-svc`

- Alerte « taux d'erreurs » : seuil de 3 % sur 7 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 400 ms pendant 13 minutes.
- Redémarrage : `kubectl rollout restart deploy/survey-svc` ; compter environ 34 secondes.
- Dépendances : MariaDB (schéma `surveys`), Redis, `gateway`.
- Tableau de bord : `grafana/d/survey-svc`.
- Contact : équipe social, canal `#nebula-surveys`.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-surveys`.
- Historique : 3 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
