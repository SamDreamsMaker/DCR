# Runbook `friend-svc`

- Alerte « taux d'erreurs » : seuil de 4 % sur 6 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 900 ms pendant 10 minutes.
- Redémarrage : `kubectl rollout restart deploy/friend-svc` ; compter environ 59 secondes.
- Dépendances : MariaDB (schéma `friends`), Redis, `gateway`.
- Tableau de bord : `grafana/d/friend-svc`.
- Contact : équipe social, canal `#nebula-friends`.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-friends`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
