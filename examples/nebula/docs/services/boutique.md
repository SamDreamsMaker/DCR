# Service boutique (`shop-svc`)

Vend des objets contre la monnaie virtuelle du jeu.

- Le catalogue des offres est rechargé toutes les 10 minutes.
- Un achat débite le portefeuille du joueur puis demande l'attribution de l'objet à `inventory-svc` par `POST /v2/players/{playerId}/inventory/grants`.
- Les prix sont exprimés en « éclats », toujours en nombre entier.
- Un remboursement est possible pendant 14 jours si l'objet n'a pas été utilisé.
- La boutique n'effectue aucun transfert entre joueurs.
