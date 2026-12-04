# Service tutoriel (`tutorial-svc`)

Suit la progression des nouveaux joueurs dans le tutoriel.

## Données (schéma `tutorial`)

- `tutorial_steps` : données principales.
- `tutorial_progress` : données associées.

## API

- `GET /v2/tutorial` : lecture, réponse mise en cache 223 secondes.
- `POST /v2/tutorial` : création ou modification.

## Événements publiés

`tutorial.created`, `tutorial.updated`.

## Limite

Le tutoriel compte 9 étapes.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-tutorial`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
