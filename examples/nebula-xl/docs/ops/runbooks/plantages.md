# Runbook `crash-svc`

- Alerte « taux d'erreurs » : seuil de 2 % sur 7 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 400 ms pendant 11 minutes.
- Redémarrage : `kubectl rollout restart deploy/crash-svc` ; compter environ 52 secondes.
- Dépendances : MariaDB (schéma `crashes`), Redis, `gateway`.
- Tableau de bord : `grafana/d/crash-svc`.
- Contact : équipe expérience joueur, canal `#nebula-crashes`.

## Suivi du document

- Responsable : équipe outillage.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-crashes`.
- Historique : 2 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
