# Note de cadrage : classement saisonnier (leaderboard)

## Contraintes

**Provenance des résultats**
- `svc-match` : l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste de `player_id` et `score`) est « la seule source autorisée pour les autres services qui ont besoin des résultats ». Il ne faut donc pas lire le schéma `match`, ni les tables `match_results`.
- Livraison au moins une fois (`svc-match`, `adr-outbox`) : le consommateur doit dédupliquer sur `match_id`.
- L'ordre n'est garanti que par agrégat (`adr-outbox`).
- Volumétrie : environ 40 parties terminées par seconde en pointe (`svc-match`).

**Stockage**
- `backend-rules`, règle 2 : un service est seul propriétaire de son schéma MariaDB. Le classement doit donc vivre dans un schéma propre, soit celui d'un nouveau service, soit celui d'un service existant désigné. La documentation ne tranche pas.
- Redis (`cache-redis`) n'est jamais une source de vérité. Un `ZSET` de classement peut avoir un TTL jusqu'à 3 600 s (au lieu de 300 s), à condition qu'une tâche de reconstruction depuis MariaDB existe.
- Clés au format `{service}:{entité}:{identifiant}`. Invalidation par `DEL` à l'écriture. Valeur de 64 Ko maximum.
- `db-mariadb` :
  - InnoDB, transaction de 2 s maximum.
  - Colonnes `created_at` et `updated_at` sur toute table.
  - Verrouillage par identifiant croissant.
  - Migrations Flyway relues par un second développeur.
  - Pas de procédures stockées.
  - Index obligatoire pour toute requête de plus de 10 par seconde.
  - Aucune jointure ni clé étrangère entre schémas.

**API pour les serveurs de jeu**
- Passage obligatoire par `gateway`. Aucun accès direct à MariaDB ni à Redis (`backend-rules`).
- `api-conventions` :
  - Route sous `/v2/` (`/v1/` est gelé), ressources au pluriel et en anglais.
  - Pagination par curseur, 100 éléments au maximum par page.
  - Limite de 50 requêtes/s par jeton de serveur de jeu, puis `429`.
  - Erreurs en `problem+json`.
- `api-auth` :
  - Il faut une nouvelle portée (par exemple en lecture sur le classement), ajoutée à `gateway/scopes.yaml` et validée par l'équipe sécurité. Les portées actuelles sont `match:read`, `profile:read`, etc.
  - Le joueur est transmis dans le chemin ou le corps, jamais déduit du jeton.
- `ops-observability` : objectif p95 inférieur à 250 ms à `gateway`.

**Données personnelles** (`data-privacy`)
- Ne stocker que `player_id`. Le pseudonyme est demandé à `profile-svc` à l'affichage.
- Sur `profile.deleted`, supprimer ou anonymiser les données du joueur sous 30 jours.

**Durée de conservation des saisons terminées** : aucune règle dans la documentation (voir « Informations manquantes »).

## Composants et données impactés
- `match-svc` : producteur de `match.finished`, sans modification a priori.
- Un composant propriétaire du classement, nouveau ou existant, à décider, avec son schéma MariaDB, sa table `*_outbox` si des événements sont émis, et un consommateur idempotent de `match.finished`.
- Redis : projection `ZSET` et tâche de reconstruction.
- `gateway` : nouvelles routes `/v2/` et `scopes.yaml`.
- `profile-svc` : fournit les pseudonymes, et son événement `profile.deleted` est à consommer.
- Tests Pact pour les endpoints consommés par les serveurs de jeu, et SDK Unreal éventuel (`api-sdk-unreal` n'a pas été consulté).

## Risques de régression
- Le pic de 40 parties/s multiplié par le nombre de joueurs par partie produit de nombreuses écritures. Vérifier les transactions de moins de 2 s et l'ordre de verrouillage.
- Des doublons de `match.finished` fausseraient les scores sans déduplication.
- Un `ZSET` obsolète (TTL de 3 600 s) peut diverger de MariaDB.
- Une lecture directe du schéma `match` violerait la règle 2.
- Blue/green (`ops-deploy`) : migration rétrocompatible en expand/contract, et retour arrière en moins de 5 minutes.
- Stocker le pseudonyme violerait `data-privacy`.
- Un mauvais dimensionnement de la limite de 50 requêtes/s par jeton pourrait provoquer des `429`.

## Plan d'implémentation
1. Décider du propriétaire du classement. Un ADR est requis si l'on déroge à une règle (`backend-rules`).
2. Définir les règles de saison (début, fin, calcul du score) et la durée de conservation avec le produit.
3. Créer le schéma (migration Flyway) et le consommateur idempotent de `match.finished`, dédupliqué sur `match_id`.
4. Ajouter la projection Redis (TTL de 3 600 s au maximum) et sa tâche de reconstruction.
5. Exposer `GET /v2/...` avec pagination par curseur, la nouvelle portée et l'objectif de latence.
6. Gérer `profile.deleted` et la purge des saisons terminées.
7. Tests : Testcontainers, Pact, test de charge si le trafic dépasse 20 requêtes/s, tests de concurrence parallèles, couverture de 80 %.
8. Tableau de bord et alerte (erreurs à 1 % sur 5 minutes), drapeau `flagd` désactivé par défaut, mise en production le mardi ou le jeudi entre 10 h et 16 h.

**Informations manquantes :** durée de conservation des classements des saisons terminées (aucun document ne la fixe) ; propriétaire du classement et schéma associé ; durée, calendrier et formule de calcul des saisons ; nom de la portée à créer ; trafic attendu sur les lectures ; contenu d'un schéma ou d'une purge propre à `match` (aucun `schema-match` n'existe).