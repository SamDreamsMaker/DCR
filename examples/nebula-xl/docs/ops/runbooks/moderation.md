# Runbook `moderation-svc`

- Alerte « taux d'erreurs » : seuil de 3 % sur 12 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 800 ms pendant 16 minutes.
- Redémarrage : `kubectl rollout restart deploy/moderation-svc` ; compter environ 45 secondes.
- Dépendances : MariaDB (schéma `moderation`), Redis, `gateway`.
- Tableau de bord : `grafana/d/moderation-svc`.
- Contact : équipe social, canal `#nebula-moderation`.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-moderation`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
