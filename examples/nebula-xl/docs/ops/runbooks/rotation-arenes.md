# Runbook `map-svc`

- Alerte « taux d'erreurs » : seuil de 3 % sur 7 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 800 ms pendant 10 minutes.
- Redémarrage : `kubectl rollout restart deploy/map-svc` ; compter environ 69 secondes.
- Dépendances : MariaDB (schéma `maps`), Redis, `gateway`.
- Tableau de bord : `grafana/d/map-svc`.
- Contact : équipe économie, canal `#nebula-maps`.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-maps`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
