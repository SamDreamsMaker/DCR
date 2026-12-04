# Runbook `replay-svc`

- Alerte « taux d'erreurs » : seuil de 3 % sur 15 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 800 ms pendant 14 minutes.
- Redémarrage : `kubectl rollout restart deploy/replay-svc` ; compter environ 22 secondes.
- Dépendances : MariaDB (schéma `replays`), Redis, `gateway`.
- Tableau de bord : `grafana/d/replay-svc`.
- Contact : équipe économie, canal `#nebula-replays`.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-replays`.
- Historique : 8 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
