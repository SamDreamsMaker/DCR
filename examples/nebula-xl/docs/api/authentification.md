# Authentification des appels

- Les serveurs de jeu s'authentifient auprès de `gateway` par mTLS, puis présentent un jeton de service JWT valable 15 minutes.
- Chaque route déclare la portée (scope) qu'elle exige. Portées existantes : `inventory:read`, `inventory:write`, `profile:read`, `profile:write`, `match:read`, `match:write`.
- Toute nouvelle portée est ajoutée au fichier `gateway/scopes.yaml` et validée par l'équipe sécurité.
- Le joueur concerné par l'appel est transmis dans le chemin ou le corps de la requête ; il n'est jamais déduit du jeton.
- Les jetons ne sont jamais journalisés.
