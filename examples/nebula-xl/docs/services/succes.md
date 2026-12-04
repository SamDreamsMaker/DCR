# Service succès (`achievement-svc`)

Enregistre les succès débloqués par les joueurs.

## Données (schéma `achievements`)

- `achievements` : données principales.
- `player_achievements` : données associées.

## API

- `GET /v2/achievements` : lecture, réponse mise en cache 187 secondes.
- `POST /v2/achievements` : création ou modification.

## Événements publiés

`achievements.created`, `achievements.updated`.

## Limite

Le jeu compte 180 succès.

## Suivi du document

- Responsable : équipe social.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-achievements`.
- Historique : 5 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
