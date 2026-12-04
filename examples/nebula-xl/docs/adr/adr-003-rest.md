# ADR-003 : REST plutôt que gRPC

**Statut :** accepté.

## Décision

Les API offertes aux serveurs de jeu sont en REST/JSON. gRPC a été écarté : l'outillage Unreal de l'équipe ne le prenait pas en charge de façon fiable.

## Conséquences

- Les contrats sont décrits en OpenAPI 3.1.
- Le surcoût de sérialisation JSON est accepté.
- La décision sera réexaminée si un service dépasse 2 000 requêtes par seconde.
