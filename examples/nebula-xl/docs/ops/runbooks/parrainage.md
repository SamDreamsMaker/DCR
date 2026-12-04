# Runbook `referral-svc`

- Alerte « taux d'erreurs » : seuil de 2 % sur 6 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 600 ms pendant 8 minutes.
- Redémarrage : `kubectl rollout restart deploy/referral-svc` ; compter environ 56 secondes.
- Dépendances : MariaDB (schéma `referrals`), Redis, `gateway`.
- Tableau de bord : `grafana/d/referral-svc`.
- Contact : équipe social, canal `#nebula-referrals`.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-referrals`.
- Historique : 7 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
