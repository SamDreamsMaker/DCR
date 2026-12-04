# Conventions d'API

- Style REST, JSON, version dans le chemin : toute nouvelle route est créée sous `/v2/`. Le préfixe `/v1/` est gelé.
- Erreurs au format `application/problem+json` (RFC 7807), avec un champ `code` stable.
- Pagination par curseur (`?cursor=`), 100 éléments au maximum par page. La pagination par numéro de page est interdite.
- Limite de débit : 50 requêtes par seconde et par jeton de serveur de jeu ; au-delà, réponse `429`.
- Noms de ressources au pluriel et en anglais, par exemple `/v2/players/{playerId}/inventory`.
- Les identifiants exposés sont des chaînes opaques, jamais des entiers auto-incrémentés.
- Un endpoint de modification renvoie l'état résultant de la ressource.
