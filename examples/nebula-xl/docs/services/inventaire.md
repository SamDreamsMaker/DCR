# Service inventaire (`inventory-svc`)

Gère les objets possédés par les joueurs.

## Données (schéma `inventory`)

- `items` : catalogue des objets.
- `item_instances` : un exemplaire possédé. Colonnes clés : `id`, `item_id`, `owner_player_id`, `locked`.
- `inventory_outbox` : événements à publier (outbox).

## Invariants

- Un exemplaire a exactement un propriétaire à tout instant.
- Un exemplaire dont `locked = 1` (équipé en partie classée) ne peut être ni vendu ni cédé.
- Un joueur possède au plus 500 exemplaires.

## API existante

- `GET /v2/players/{playerId}/inventory` : réponse mise en cache 60 secondes sous la clé `inventory:player:{playerId}`.
- `POST /v2/players/{playerId}/inventory/grants` : attribution d'un objet (portée `inventory:write`).

## Événements publiés

`inventory.item_granted`, `inventory.item_removed`.

## Point d'attention

Le cache d'inventaire est la première source de régressions : toute écriture doit invalider la clé de chaque joueur touché.
