# Runbook `bot-svc`

- Alerte « taux d'erreurs » : seuil de 4 % sur 9 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 500 ms pendant 5 minutes.
- Redémarrage : `kubectl rollout restart deploy/bot-svc` ; compter environ 45 secondes.
- Dépendances : MariaDB (schéma `bots`), Redis, `gateway`.
- Tableau de bord : `grafana/d/bot-svc`.
- Contact : équipe économie, canal `#nebula-bots`.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-bots`.
- Historique : 9 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
