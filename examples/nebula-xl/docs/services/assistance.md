# Service assistance (`support-svc`)

Gère les demandes d'assistance des joueurs.

## Données (schéma `support`)

- `tickets` : données principales.
- `ticket_messages` : données associées.

## API

- `GET /v2/support` : lecture, réponse mise en cache 124 secondes.
- `POST /v2/support` : création ou modification.

## Événements publiés

`support.created`, `support.updated`.

## Limite

Une demande reçoit une première réponse sous 48 heures.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-support`.
- Historique : 2 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
