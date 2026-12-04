# Runbook `party-svc`

- Alerte « taux d'erreurs » : seuil de 3 % sur 10 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 400 ms pendant 18 minutes.
- Redémarrage : `kubectl rollout restart deploy/party-svc` ; compter environ 54 secondes.
- Dépendances : MariaDB (schéma `parties`), Redis, `gateway`.
- Tableau de bord : `grafana/d/party-svc`.
- Contact : équipe social, canal `#nebula-parties`.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-parties`.
- Historique : 9 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
