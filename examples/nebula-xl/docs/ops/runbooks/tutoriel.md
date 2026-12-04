# Runbook `tutorial-svc`

- Alerte « taux d'erreurs » : seuil de 4 % sur 9 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 900 ms pendant 18 minutes.
- Redémarrage : `kubectl rollout restart deploy/tutorial-svc` ; compter environ 48 secondes.
- Dépendances : MariaDB (schéma `tutorial`), Redis, `gateway`.
- Tableau de bord : `grafana/d/tutorial-svc`.
- Contact : équipe plateforme, canal `#nebula-tutorial`.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-tutorial`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
