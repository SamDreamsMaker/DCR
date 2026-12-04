# Service chat (`chat-svc`)

Achemine les messages des salons et les messages privés.

## Données (schéma `chat`)

- `channels` : données principales.
- `messages` : données associées.

## API

- `GET /v2/chat` : lecture, réponse mise en cache 240 secondes.
- `POST /v2/chat` : création ou modification.

## Événements publiés

`chat.created`, `chat.updated`.

## Limite

Un message fait au plus 500 caractères.

## Suivi du document

- Responsable : équipe données.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-chat`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
