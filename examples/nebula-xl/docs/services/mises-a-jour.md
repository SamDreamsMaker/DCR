# Service mises à jour (`patch-svc`)

Publie les manifestes de mise à jour du client.

## Données (schéma `patcher`)

- `builds` : données principales.
- `manifests` : données associées.

## API

- `GET /v2/patcher` : lecture, réponse mise en cache 204 secondes.
- `POST /v2/patcher` : création ou modification.

## Événements publiés

`patcher.created`, `patcher.updated`.

## Limite

Trois versions du client restent téléchargeables.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : avril 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-patcher`.
- Historique : 14 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
