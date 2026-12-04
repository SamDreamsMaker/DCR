# Service de parties (`match-svc`)

Gère les files d'attente, les parties et leurs résultats.

## Données (schéma `match`)

- `matches` : `id`, `mode`, `started_at`, `finished_at`.
- `match_results` : un résultat par joueur et par partie (`match_id`, `player_id`, `score`, `rank`).
- `match_outbox` : événements à publier.

## Événements publiés

- `match.started`
- `match.finished` : contient `match_id`, `mode`, `finished_at` et la liste des résultats (`player_id`, `score`). C'est la seule source autorisée pour les autres services qui ont besoin des résultats.

## Garantie de livraison

Les événements sont livrés au moins une fois : un consommateur peut recevoir deux fois le même `match.finished` et doit dédupliquer sur `match_id`.

## Volumétrie

Environ 40 parties terminées par seconde en pointe.
