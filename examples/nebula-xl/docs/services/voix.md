# Service voix (`voice-svc`)

Ouvre et ferme les canaux vocaux des groupes.

## Données (schéma `voice`)

- `voice_rooms` : données principales.
- `voice_tokens` : données associées.

## API

- `GET /v2/voice` : lecture, réponse mise en cache 108 secondes.
- `POST /v2/voice` : création ou modification.

## Événements publiés

`voice.created`, `voice.updated`.

## Limite

Un canal vocal est fermé après 10 minutes sans participant.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-voice`.
- Historique : 9 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
