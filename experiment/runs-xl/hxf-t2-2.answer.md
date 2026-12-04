# Note de cadrage : classement saisonnier (leaderboard)

## Contraintes

- **Source des résultats** : uniquement l'événement `match.finished` de `match-svc`. Il contient `match_id`, `mode`, `finished_at` et la liste des résultats (`player_id`, `score`). Il est « la seule source autorisée » pour les autres services (svc-match). Lire le schéma `match` directement est interdit (backend-rules, règle 2).
- **Livraison au moins une fois** : le consommateur doit dédupliquer sur `match_id` (svc-match, adr-outbox). L'ordre n'est garanti que pour un même agrégat.
- **Stockage** : le classement fait partie d'un nouveau service propriétaire de son schéma MariaDB, ou d'un service existant désigné. MariaDB est la source de vérité. Redis n'est jamais une source de vérité (backend-rules, règle 6). Redis n'est qu'un cache reconstructible. Exception pour les classements : un `ZSET` peut avoir un TTL jusqu'à 3 600 s (le maximum général est de 300 s), à condition qu'une tâche de reconstruction depuis MariaDB existe (cache-redis). Les clés suivent le format `{service}:{entité}:{identifiant}`. Redis est invalidé par `DEL` après le commit.
- **Accès des serveurs de jeu** : uniquement via `gateway`, jamais en direct vers MariaDB ou Redis (backend-rules, règle 1). Authentification par mTLS et JWT de 15 min (api-auth). Une nouvelle portée, par exemple une portée de lecture du classement, doit être ajoutée à `gateway/scopes.yaml` et validée par l'équipe sécurité. Le joueur est passé dans le chemin ou le corps de la requête.
- **API** : routes sous `/v2/`, le préfixe `/v1/` est gelé. Ressources au pluriel et en anglais. Pagination par curseur, 100 éléments au maximum par page. Erreurs en `application/problem+json`. Limite de 50 req/s par jeton, au-delà `429` (api-conventions). Les identifiants exposés sont des chaînes opaques.
- **MariaDB 10.11** : transactions de 2 s au maximum. Verrous pris par identifiant croissant. Pas de jointure ni de clé étrangère entre schémas. Colonnes `created_at` et `updated_at` partout. Migrations Flyway relues par un second développeur. Index obligatoire pour toute requête de plus de 10/s (db-mariadb). Les procédures stockées sont interdites.
- **Écritures** : tout endpoint qui modifie un état exige `Idempotency-Key` (conservée 24 h). L'état et son événement sont écrits dans la même transaction via l'outbox, purgée après 7 jours (backend-rules, adr-outbox).
- **Données personnelles** : le classement stocke `player_id`, jamais le pseudonyme, qui est demandé à `profile-svc` à l'affichage. Sur `profile.deleted`, les données du joueur sont supprimées ou anonymisées sous 30 jours (data-privacy). Aucun pseudonyme dans les journaux (ops-observability).
- **Déploiement** : blue/green, donc migration rétrocompatible en expand/contract sur deux livraisons. Drapeau `flagd` désactivé par défaut. Mises en production le mardi et le jeudi, de 10 h à 16 h. Retour arrière en moins de 5 min (ops-deploy). Dates en UTC (adr-dates-utc).
- **Qualité et observabilité** : Testcontainers MariaDB, tests Pact sur les endpoints consommés par les serveurs de jeu, couverture de 80 % sur la couche domaine, tests de concurrence en parallèle (qa-testing). Un test de charge est obligatoire au-delà de 20 req/s. Objectif p95 < 250 ms à `gateway`. Alerte sur un taux d'erreurs de 1 % sur 5 min, avec tableau de bord (ops-observability).

## Composants et données impactés

- `match-svc` : producteur de `match.finished`, normalement sans changement. Il émet environ 40 parties terminées par seconde en pointe (svc-match).
- Nouveau consommateur (nouveau `ranking-svc` ou service existant, à décider) avec son schéma, sa table outbox et son éventuel `ZSET` Redis.
- `gateway` : nouvelle route `/v2/` et nouvelle portée dans `scopes.yaml`.
- `profile-svc` : fournit les pseudonymes et émet `profile.deleted`.
- Flux `nebula.events`, qui repose sur NATS JetStream (adr-flux-evenements).
- Contrats Pact avec les serveurs de jeu Unreal.

## Risques de régression

- Doublons de `match.finished` qui fausseraient les scores, si la déduplication sur `match_id` est absente.
- Une lecture directe du schéma `match` violerait la règle 2.
- Un TTL Redis de 3 600 s servirait des classements périmés. L'invalidation à l'écriture est à concevoir pour un `ZSET` reconstruit.
- Charge d'écriture d'environ 40 parties par seconde, chacune avec plusieurs résultats. Risque de transactions de plus de 2 s ou d'interblocages si l'ordre des verrous n'est pas respecté.
- Une migration non rétrocompatible casserait le blue/green.
- Un pseudonyme stocké ou journalisé violerait le RGPD.
- Une route servie au-delà de 50 req/s par jeton ou en dehors de p95 < 250 ms.

## Plan d'implémentation

1. Décider du service propriétaire. Un nouveau service demande une fiche, un schéma et un ADR si la règle 2 est contournée.
2. Créer le schéma MariaDB par migration Flyway expand : scores par joueur et par saison, avec `season_id`, une table des matchs traités pour la déduplication et une table outbox. Ajouter les index.
3. Consommer `match.finished` de façon idempotente, avec mise à jour transactionnelle des scores.
4. Exposer `GET /v2/...` avec pagination par curseur, la portée et le contrat Pact. Prévoir le projet de `ZSET` avec une tâche de reconstruction.
5. Gérer `profile.deleted` (suppression ou anonymisation sous 30 jours).
6. Ajouter métriques, tableau de bord et alerte, puis les tests (intégration, concurrence, charge).
7. Livrer derrière un drapeau `flagd` en mardi ou jeudi, entre 10 h et 16 h.

## Informations manquantes

La **durée de conservation des classements des saisons terminées est absente de la documentation** (aucune règle de rétention trouvée). Elle n'a donc pas été supposée. Les autres schémas ont chacun leur propre purge, par exemple 120 jours pour `party_members`, qui n'est pas transposable. Sont aussi absents : la définition d'une saison (durée, dates, bascule), la formule de calcul du classement (`score` seul, ou `rank` et mode), les modes concernés, le service propriétaire, le nom de la portée et du schéma, ainsi que le trafic attendu en lecture.