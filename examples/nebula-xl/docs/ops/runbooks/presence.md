# Runbook `presence-svc`

- Alerte « taux d'erreurs » : seuil de 5 % sur 12 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 800 ms pendant 9 minutes.
- Redémarrage : `kubectl rollout restart deploy/presence-svc` ; compter environ 53 secondes.
- Dépendances : MariaDB (schéma `presence`), Redis, `gateway`.
- Tableau de bord : `grafana/d/presence-svc`.
- Contact : équipe plateforme, canal `#nebula-presence`.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-presence`.
- Historique : 12 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
