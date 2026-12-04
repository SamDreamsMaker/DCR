# Runbook `config-svc`

- Alerte « taux d'erreurs » : seuil de 3 % sur 8 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 400 ms pendant 18 minutes.
- Redémarrage : `kubectl rollout restart deploy/config-svc` ; compter environ 43 secondes.
- Dépendances : MariaDB (schéma `config`), Redis, `gateway`.
- Tableau de bord : `grafana/d/config-svc`.
- Contact : équipe social, canal `#nebula-config`.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-config`.
- Historique : 8 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
