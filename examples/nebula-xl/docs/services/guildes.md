# Service guildes (`guild-svc`)

Gère les guildes, leurs rôles et leurs invitations.

## Données (schéma `guilds`)

- `guilds` : données principales.
- `guild_members` : données associées.

## API

- `GET /v2/guilds` : lecture, réponse mise en cache 161 secondes.
- `POST /v2/guilds` : création ou modification.

## Événements publiés

`guilds.created`, `guilds.updated`.

## Limite

Une guilde compte au plus 50 membres.

## Suivi du document

- Responsable : équipe moteur.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-guilds`.
- Historique : 5 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
