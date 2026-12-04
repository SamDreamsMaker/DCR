# Service quêtes (`quest-svc`)

Distribue les quêtes quotidiennes et suit leur avancement.

## Données (schéma `quests`)

- `quests` : données principales.
- `quest_progress` : données associées.

## API

- `GET /v2/quests` : lecture, réponse mise en cache 79 secondes.
- `POST /v2/quests` : création ou modification.

## Événements publiés

`quests.created`, `quests.updated`.

## Limite

Trois quêtes sont proposées par jour et par joueur.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-quests`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
