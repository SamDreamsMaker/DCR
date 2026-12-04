# Service parrainage (`referral-svc`)

Suit les parrainages entre joueurs.

## Données (schéma `referrals`)

- `referral_codes` : données principales.
- `referrals` : données associées.

## API

- `GET /v2/referrals` : lecture, réponse mise en cache 189 secondes.
- `POST /v2/referrals` : création ou modification.

## Événements publiés

`referrals.created`, `referrals.updated`.

## Limite

Un joueur peut parrainer 10 personnes.

## Suivi du document

- Responsable : équipe client.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-referrals`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
