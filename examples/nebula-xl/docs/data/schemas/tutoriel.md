# Schéma `tutorial` (MariaDB)

- Propriétaire : `tutorial-svc`.
- Tables : `tutorial_steps` (environ 83 millions de lignes), `tutorial_progress` (environ 353 millions).
- Index principaux : `tutorial_steps(id)`, `tutorial_progress(created_at)`.
- Croissance : environ 1 % par mois.
- Purge : les lignes de `tutorial_progress` de plus de 180 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-tutorial`.
- Historique : 4 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
