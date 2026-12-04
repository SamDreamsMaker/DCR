# Runbook `support-svc`

- Alerte « taux d'erreurs » : seuil de 2 % sur 7 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 500 ms pendant 11 minutes.
- Redémarrage : `kubectl rollout restart deploy/support-svc` ; compter environ 49 secondes.
- Dépendances : MariaDB (schéma `support`), Redis, `gateway`.
- Tableau de bord : `grafana/d/support-svc`.
- Contact : équipe économie, canal `#nebula-support`.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-support`.
- Historique : 3 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
