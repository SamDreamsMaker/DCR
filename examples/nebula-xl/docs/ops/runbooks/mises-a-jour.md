# Runbook `patch-svc`

- Alerte « taux d'erreurs » : seuil de 2 % sur 9 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 800 ms pendant 8 minutes.
- Redémarrage : `kubectl rollout restart deploy/patch-svc` ; compter environ 51 secondes.
- Dépendances : MariaDB (schéma `patcher`), Redis, `gateway`.
- Tableau de bord : `grafana/d/patch-svc`.
- Contact : équipe plateforme, canal `#nebula-patcher`.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-patcher`.
- Historique : 6 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
