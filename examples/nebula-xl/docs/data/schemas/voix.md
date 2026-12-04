# Schéma `voice` (MariaDB)

- Propriétaire : `voice-svc`.
- Tables : `voice_rooms` (environ 43 millions de lignes), `voice_tokens` (environ 150 millions).
- Index principaux : `voice_rooms(id)`, `voice_tokens(created_at)`.
- Croissance : environ 8 % par mois.
- Purge : les lignes de `voice_tokens` de plus de 180 jours sont supprimées chaque nuit.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `schema-voice`.
- Historique : 9 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
