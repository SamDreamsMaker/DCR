# Service flotte (`fleet-svc`)

Alloue les serveurs de jeu Unreal aux parties.

## Données (schéma `fleet`)

- `hosts` : données principales.
- `allocations` : données associées.

## API

- `GET /v2/fleet` : lecture, réponse mise en cache 182 secondes.
- `POST /v2/fleet` : création ou modification.

## Événements publiés

`fleet.created`, `fleet.updated`.

## Limite

Un serveur de jeu héberge une seule partie à la fois.

## Suivi du document

- Responsable : équipe outillage.
- Dernière relecture : octobre 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-fleet`.
- Historique : 3 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
