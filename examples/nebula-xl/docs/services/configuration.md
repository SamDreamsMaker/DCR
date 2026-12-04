# Service configuration (`config-svc`)

Distribue les paramètres distants aux clients et aux serveurs de jeu.

## Données (schéma `config`)

- `settings` : données principales.
- `setting_versions` : données associées.

## API

- `GET /v2/config` : lecture, réponse mise en cache 198 secondes.
- `POST /v2/config` : création ou modification.

## Événements publiés

`config.created`, `config.updated`.

## Limite

Un paramètre modifié est visible en moins de 60 secondes.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 12 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-config`.
- Historique : 2 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
