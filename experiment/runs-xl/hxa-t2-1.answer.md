**Note de cadrage : classement saisonnier des joueurs**

**Contraintes**
- **Origine des résultats.** `services/matchmaking.md` indique que l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste de `player_id` et `score`) est « la seule source autorisée » pour les autres services. Le classement doit donc consommer cet événement. Il ne doit pas lire `match.match_results`, car `architecture/regles-backend.md` règle 2 interdit de lire le schéma d'un autre service.
- **Livraison.** `matchmaking.md` et ADR-007 garantissent une livraison au moins une fois. Il faut dédupliquer sur `match_id`.
- **Volumétrie.** `matchmaking.md` annonce environ 40 parties terminées par seconde en pointe.
- **Stockage durable.** Un nouveau service propriétaire de son propre schéma MariaDB 10.11 (règle 2). Les contraintes de `data/mariadb.md` s'appliquent :
  - colonnes `created_at` et `updated_at` sur chaque table ;
  - migrations Flyway `V<année><mois><jour>_<n>__description.sql`, relues par un second développeur ;
  - transaction de 2 s maximum ;
  - index sur toute requête de plus de 10 par seconde ;
  - pas de jointure ni de clé étrangère entre schémas ;
  - pas de procédure stockée.
- **Cache Redis.** `data/redis.md` fixe un TTL maximal de 300 s. Une exception autorise 3 600 s pour un `ZSET` de classement, à condition qu'une tâche de reconstruction depuis MariaDB existe. Redis n'est jamais une source de vérité. Les clés suivent le format `{service}:{entité}:{identifiant}`. Une valeur fait 64 Ko au maximum. L'invalidation se fait par `DEL` après commit.
- **Accès par les serveurs de jeu.** Ils passent uniquement par `gateway` (règle 1). Les appels entre services ont un délai maximal de 800 ms et 2 tentatives (règle 3). Une route nouvelle se crée sous `/v2/`, par exemple `/v2/seasons/{seasonId}/leaderboard`. Elle utilise une pagination par curseur de 100 éléments au maximum, des identifiants opaques, des noms de ressources au pluriel et en anglais, et le format d'erreur `problem+json` (`api/conventions.md`). La limite est de 50 requêtes par seconde et par jeton de serveur de jeu.
- **Écritures.** L'état et l'événement sont écrits dans la même transaction (règle 5, ADR-007). Un endpoint qui modifie un état exige `Idempotency-Key`, conservée 24 h (règle 4).
- **Données personnelles.** `data/donnees-personnelles.md` interdit de stocker le pseudonyme : on garde `player_id` et on interroge `profile-svc` à l'affichage. Sur `profile.deleted`, les données du joueur sont supprimées ou anonymisées sous 30 jours.

**Composants et données impactés**
- `match-svc` : source des événements, sans changement attendu. Il faut vérifier que `match.finished` suffit (voir informations manquantes).
- Nouveau service de classement, avec son schéma. Il consomme `nebula.events`, et les tables sont à concevoir.
- Redis : projection `ZSET` avec une tâche de reconstruction.
- `gateway` : nouvelle route de lecture `/v2/`.
- `profile-svc` : lecture des pseudonymes et consommation de `profile.deleted`.
- `outbox-relay` et `nebula.events` : le nouveau service s'abonne.
- `data/analytique.md` : à examiner si les classements sont exportés (événements bruts 24 mois, puis agrégats mensuels).

**Risques de régression**
- Un double comptage si la déduplication sur `match_id` est absente, car la livraison est au moins une fois.
- Un classement incohérent si des événements arrivent dans le désordre. L'ordre n'est garanti que pour un même agrégat (ADR-007).
- Une charge de lecture qui dépasse 50 requêtes par seconde et par jeton, ou un TTL Redis supérieur à 3 600 s.
- Une violation des règles 1 et 2 (accès direct à Redis ou MariaDB, lecture de `match_results`) lors d'une implémentation rapide.
- Un pseudonyme stocké dans le classement, ce qui violerait le RGPD.
- Un `ZSET` qui dépasse 64 Ko par valeur, selon la façon dont il est découpé.
- Une transaction de mise à jour qui dépasse 2 s en pointe à 40 parties par seconde.

**Plan d'implémentation**
1. Choisir le propriétaire du classement : un nouveau service ou une extension de `match-svc`. Écrire un ADR si une règle fait l'objet d'une dérogation.
2. Écrire les migrations Flyway : scores par saison et par joueur, table de déduplication sur `match_id`, index adaptés.
3. Consommer `match.finished` de façon idempotente, et traiter `profile.deleted`.
4. Mettre en place la projection `ZSET` (TTL ≤ 3 600 s), la tâche de reconstruction depuis MariaDB et l'invalidation par `DEL`.
5. Exposer `GET /v2/...` via `gateway`, avec pagination par curseur et pseudonymes récupérés auprès de `profile-svc`.
6. Tester la déduplication, le rejeu, la reconstruction du cache et la charge à 40 parties par seconde.

**Informations manquantes :** la durée de conservation des classements des saisons terminées n'est pas documentée. Les recherches « classement », « leaderboard » et « saison » ne renvoient que l'exception Redis. Les documents suivants ne donnent aucune durée de conservation pour ces classements :
- `data/mariadb.md` ;
- `data/analytique.md` ;
- `data/donnees-personnelles.md` ;
- ADR-007.

Je n'ai pas lu `ops/sauvegardes.md`.

Les points suivants sont aussi absents :
- la définition d'une saison (durée, dates, remise à zéro) ;
- la formule de calcul des points (le seul champ disponible dans `match.finished` est `score`) ;
- le service propriétaire du classement ;
- le volume de joueurs et la fréquence de lecture attendue.