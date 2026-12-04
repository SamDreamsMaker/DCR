# Runbook `spectator-svc`

- Alerte « taux d'erreurs » : seuil de 2 % sur 14 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 500 ms pendant 17 minutes.
- Redémarrage : `kubectl rollout restart deploy/spectator-svc` ; compter environ 25 secondes.
- Dépendances : MariaDB (schéma `spectator`), Redis, `gateway`.
- Tableau de bord : `grafana/d/spectator-svc`.
- Contact : équipe économie, canal `#nebula-spectator`.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-spectator`.
- Historique : 14 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
