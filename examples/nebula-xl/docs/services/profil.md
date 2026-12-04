# Service profil (`profile-svc`)

Gère les comptes des joueurs.

## Données (schéma `profile`)

- `players` : `id`, `display_name`, `region`, `deleted_at`.
- `preferences` : réglages par joueur.

## API existante

- `GET /v2/players/{playerId}` : profil public (pseudonyme, région).
- `PATCH /v2/players/{playerId}` : mise à jour (portée `profile:write`).

## Événements publiés

- `profile.renamed`
- `profile.deleted` : émis quand un joueur demande la suppression de son compte.

## Règles

- Un pseudonyme est unique sans tenir compte de la casse et compte 3 à 20 caractères.
- Un joueur peut changer de pseudonyme une fois tous les 30 jours.
