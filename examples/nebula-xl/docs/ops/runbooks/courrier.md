# Runbook `mail-svc`

- Alerte « taux d'erreurs » : seuil de 3 % sur 8 minutes ; vérifier d'abord le dernier déploiement.
- Alerte « latence » : p95 supérieur à 800 ms pendant 6 minutes.
- Redémarrage : `kubectl rollout restart deploy/mail-svc` ; compter environ 44 secondes.
- Dépendances : MariaDB (schéma `mail`), Redis, `gateway`.
- Tableau de bord : `grafana/d/mail-svc`.
- Contact : équipe économie, canal `#nebula-mail`.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `runbook-mail`.
- Historique : 3 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
