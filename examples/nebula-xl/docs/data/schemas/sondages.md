# Schéma `surveys` (MariaDB)

- Propriétaire : `survey-svc`.
- Tables : `surveys` (environ 41 millions de lignes), `survey_answers` (environ 74 millions).
- Index principaux : `surveys(id)`, `survey_answers(created_at)`.
- Croissance : environ 3 % par mois.
- Purge : les lignes de `survey_answers` de plus de 90 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-surveys`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
