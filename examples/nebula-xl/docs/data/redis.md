# Redis : règles d'utilisation

Redis sert uniquement de cache. Toute donnée présente dans Redis doit pouvoir être reconstruite à partir de MariaDB.

- **TTL obligatoire** sur chaque clé, 300 secondes au maximum.
- **Exception pour les classements** : un ensemble trié (`ZSET`) servant de projection de classement peut avoir un TTL allant jusqu'à 3 600 secondes, à condition qu'une tâche de reconstruction depuis MariaDB existe.
- Nommage des clés : `{service}:{entité}:{identifiant}`, par exemple `inventory:player:8841`.
- **Invalidation à l'écriture** : après un commit qui modifie une donnée, le service supprime la clé (`DEL`). Il ne la réécrit pas : elle sera rechargée à la prochaine lecture.
- Aucune règle métier ne repose sur une transaction Redis (`MULTI`/`WATCH`).
- Taille maximale d'une valeur : 64 Ko.
