# Service sondages (`survey-svc`)

Propose de courts sondages en fin de partie.

## Données (schéma `surveys`)

- `surveys` : données principales.
- `survey_answers` : données associées.

## API

- `GET /v2/surveys` : lecture, réponse mise en cache 77 secondes.
- `POST /v2/surveys` : création ou modification.

## Événements publiés

`surveys.created`, `surveys.updated`.

## Limite

Un joueur voit au plus un sondage par semaine.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-surveys`.
- Historique : 9 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
