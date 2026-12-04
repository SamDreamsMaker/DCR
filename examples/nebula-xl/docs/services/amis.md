# Service amis (`friend-svc`)

Gère les listes d'amis et les demandes d'ami.

## Données (schéma `friends`)

- `friendships` : données principales.
- `friend_requests` : données associées.

## API

- `GET /v2/friends` : lecture, réponse mise en cache 209 secondes.
- `POST /v2/friends` : création ou modification.

## Événements publiés

`friends.created`, `friends.updated`.

## Limite

Un joueur a au plus 200 amis.

## Suivi du document

- Responsable : équipe social.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-friends`.
- Historique : 7 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
