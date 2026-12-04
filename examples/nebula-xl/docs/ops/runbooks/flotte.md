# Runbook `fleet-svc`

- Alerte « taux d'erreurs » : seuil de 2 % sur 8 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 400 ms pendant 14 minutes.
- Redémarrage : `kubectl rollout restart deploy/fleet-svc` ; compter environ 36 secondes.
- Dépendances : MariaDB (schéma `fleet`), Redis, `gateway`.
- Tableau de bord : `grafana/d/fleet-svc`.
- Contact : équipe économie, canal `#nebula-fleet`.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-fleet`.
- Historique : 5 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
