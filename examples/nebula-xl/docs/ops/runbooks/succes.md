# Runbook `achievement-svc`

- Alerte « taux d'erreurs » : seuil de 4 % sur 6 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 800 ms pendant 19 minutes.
- Redémarrage : `kubectl rollout restart deploy/achievement-svc` ; compter environ 45 secondes.
- Dépendances : MariaDB (schéma `achievements`), Redis, `gateway`.
- Tableau de bord : `grafana/d/achievement-svc`.
- Contact : équipe social, canal `#nebula-achievements`.

## Suivi du document

- Responsable : équipe social.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-achievements`.
- Historique : 12 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
