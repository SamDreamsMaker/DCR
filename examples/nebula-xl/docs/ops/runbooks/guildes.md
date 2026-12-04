# Runbook `guild-svc`

- Alerte « taux d'erreurs » : seuil de 5 % sur 10 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 500 ms pendant 10 minutes.
- Redémarrage : `kubectl rollout restart deploy/guild-svc` ; compter environ 28 secondes.
- Dépendances : MariaDB (schéma `guilds`), Redis, `gateway`.
- Tableau de bord : `grafana/d/guild-svc`.
- Contact : équipe plateforme, canal `#nebula-guilds`.

## Suivi du document

- Responsable : équipe social.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-guilds`.
- Historique : 6 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
