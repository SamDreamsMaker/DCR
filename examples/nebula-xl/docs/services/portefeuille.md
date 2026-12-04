# Service portefeuille (`wallet-svc`)

Tient les soldes de monnaie virtuelle des joueurs. Il ne propose aucun transfert entre joueurs.

## Données (schéma `wallet`)

- `wallets` : données principales.
- `wallet_entries` : données associées.

## API

- `GET /v2/wallet` : lecture, réponse mise en cache 101 secondes.
- `POST /v2/wallet` : création ou modification.

## Événements publiés

`wallet.created`, `wallet.updated`.

## Limite

Un solde ne peut pas dépasser 9 999 999 éclats.

## Suivi du document

- Responsable : équipe économie.
- Dernière relecture : janvier 2026 ; prochaine relecture dans 6 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-wallet`.
- Historique : 10 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
