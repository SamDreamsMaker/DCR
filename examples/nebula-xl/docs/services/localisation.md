# Service localisation (`l10n-svc`)

Sert les textes traduits aux clients et aux autres services.

## Données (schéma `l10n`)

- `bundles` : données principales.
- `strings` : données associées.

## API

- `GET /v2/l10n` : lecture, réponse mise en cache 221 secondes.
- `POST /v2/l10n` : création ou modification.

## Événements publiés

`l10n.created`, `l10n.updated`.

## Limite

Un lot de textes pèse au plus 2 Mo.

## Suivi du document

- Responsable : équipe social.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-l10n`.
- Historique : 4 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
