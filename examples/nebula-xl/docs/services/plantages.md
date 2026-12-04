# Service plantages (`crash-svc`)

Reçoit et regroupe les rapports de plantage du client.

## Données (schéma `crashes`)

- `crash_reports` : données principales.
- `crash_groups` : données associées.

## API

- `GET /v2/crashes` : lecture, réponse mise en cache 74 secondes.
- `POST /v2/crashes` : création ou modification.

## Événements publiés

`crashes.created`, `crashes.updated`.

## Limite

Un rapport de plantage pèse au plus 5 Mo.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-crashes`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
