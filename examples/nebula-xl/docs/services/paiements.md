# Service paiements (`payment-svc`)

Traite les achats en argent réel auprès du prestataire de paiement.

## Données (schéma `payments`)

- `orders` : données principales.
- `refunds` : données associées.

## API

- `GET /v2/payments` : lecture, réponse mise en cache 84 secondes.
- `POST /v2/payments` : création ou modification.

## Événements publiés

`payments.created`, `payments.updated`.

## Limite

Une commande non confirmée est annulée après 30 minutes.

## Suivi du document

- Responsable : équipe outillage.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-payments`.
- Historique : 12 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
