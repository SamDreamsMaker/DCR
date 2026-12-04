# Runbook `chat-svc`

- Alerte « taux d'erreurs » : seuil de 4 % sur 7 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 600 ms pendant 6 minutes.
- Redémarrage : `kubectl rollout restart deploy/chat-svc` ; compter environ 66 secondes.
- Dépendances : MariaDB (schéma `chat`), Redis, `gateway`.
- Tableau de bord : `grafana/d/chat-svc`.
- Contact : équipe social, canal `#nebula-chat`.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-chat`.
- Historique : 5 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
