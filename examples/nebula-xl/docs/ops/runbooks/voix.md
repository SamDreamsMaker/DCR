# Runbook `voice-svc`

- Alerte « taux d'erreurs » : seuil de 4 % sur 15 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 700 ms pendant 18 minutes.
- Redémarrage : `kubectl rollout restart deploy/voice-svc` ; compter environ 69 secondes.
- Dépendances : MariaDB (schéma `voice`), Redis, `gateway`.
- Tableau de bord : `grafana/d/voice-svc`.
- Contact : équipe économie, canal `#nebula-voice`.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-voice`.
- Historique : 11 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
