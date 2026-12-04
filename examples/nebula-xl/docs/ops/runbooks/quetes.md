# Runbook `quest-svc`

- Alerte « taux d'erreurs » : seuil de 5 % sur 14 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 400 ms pendant 12 minutes.
- Redémarrage : `kubectl rollout restart deploy/quest-svc` ; compter environ 71 secondes.
- Dépendances : MariaDB (schéma `quests`), Redis, `gateway`.
- Tableau de bord : `grafana/d/quest-svc`.
- Contact : équipe économie, canal `#nebula-quests`.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-quests`.
- Historique : 9 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
