# Runbook `payment-svc`

- Alerte « taux d'erreurs » : seuil de 3 % sur 8 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 600 ms pendant 11 minutes.
- Redémarrage : `kubectl rollout restart deploy/payment-svc` ; compter environ 48 secondes.
- Dépendances : MariaDB (schéma `payments`), Redis, `gateway`.
- Tableau de bord : `grafana/d/payment-svc`.
- Contact : équipe expérience joueur, canal `#nebula-payments`.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-payments`.
- Historique : 4 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
