# Runbook `wallet-svc`

- Alerte « taux d'erreurs » : seuil de 5 % sur 12 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 900 ms pendant 7 minutes.
- Redémarrage : `kubectl rollout restart deploy/wallet-svc` ; compter environ 50 secondes.
- Dépendances : MariaDB (schéma `wallet`), Redis, `gateway`.
- Tableau de bord : `grafana/d/wallet-svc`.
- Contact : équipe plateforme, canal `#nebula-wallet`.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-wallet`.
- Historique : 8 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
