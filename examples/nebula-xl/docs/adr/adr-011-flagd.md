# ADR-011 : drapeaux de fonctionnalité avec flagd

**Statut :** accepté.

## Décision

Les drapeaux de fonctionnalité sont gérés par `flagd`. Un drapeau est nommé `<service>.<fonctionnalité>`, par exemple `inventory.gifting`.

## Conséquences

- Un drapeau est évalué côté service, jamais par le serveur de jeu.
- Un drapeau est supprimé du code au plus tard 60 jours après son activation complète.
- L'état des drapeaux est consultable sur le tableau de bord d'exploitation.
