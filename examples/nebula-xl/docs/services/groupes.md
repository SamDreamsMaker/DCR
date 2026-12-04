# Service groupes (`party-svc`)

Forme les groupes de joueurs avant l'entrée en file d'attente.

## Données (schéma `parties`)

- `parties` : données principales.
- `party_members` : données associées.

## API

- `GET /v2/parties` : lecture, réponse mise en cache 226 secondes.
- `POST /v2/parties` : création ou modification.

## Événements publiés

`parties.created`, `parties.updated`.

## Limite

Un groupe compte au plus 4 joueurs.

## Suivi du document

- Responsable : équipe outillage.
- Dernière relecture : avril 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-parties`.
- Historique : 7 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
