# Service modération (`moderation-svc`)

Reçoit les signalements et applique les sanctions.

## Données (schéma `moderation`)

- `reports` : données principales.
- `sanctions` : données associées.

## API

- `GET /v2/moderation` : lecture, réponse mise en cache 226 secondes.
- `POST /v2/moderation` : création ou modification.

## Événements publiés

`moderation.created`, `moderation.updated`.

## Limite

Un joueur peut envoyer 10 signalements par jour.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-moderation`.
- Historique : 14 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
