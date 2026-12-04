# Service joueurs artificiels (`bot-svc`)

Fournit les joueurs artificiels des parties d'entraînement.

## Données (schéma `bots`)

- `bot_profiles` : données principales.
- `bot_sessions` : données associées.

## API

- `GET /v2/bots` : lecture, réponse mise en cache 67 secondes.
- `POST /v2/bots` : création ou modification.

## Événements publiés

`bots.created`, `bots.updated`.

## Limite

Une partie d'entraînement accueille au plus 7 joueurs artificiels.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-bots`.
- Historique : 9 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
