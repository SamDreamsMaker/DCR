# Runbook `telemetry-svc`

- Alerte « taux d'erreurs » : seuil de 2 % sur 9 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 600 ms pendant 20 minutes.
- Redémarrage : `kubectl rollout restart deploy/telemetry-svc` ; compter environ 90 secondes.
- Dépendances : MariaDB (schéma `telemetry`), Redis, `gateway`.
- Tableau de bord : `grafana/d/telemetry-svc`.
- Contact : équipe économie, canal `#nebula-telemetry`.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-telemetry`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
