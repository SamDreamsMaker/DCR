# Schéma `quests` (MariaDB)

- Propriétaire : `quest-svc`.
- Tables : `quests` (environ 82 millions de lignes), `quest_progress` (environ 9 millions).
- Index principaux : `quests(id)`, `quest_progress(created_at)`.
- Croissance : environ 7 % par mois.
- Purge : les lignes de `quest_progress` de plus de 60 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-quests`.
- Historique : 14 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
