# Note de cadrage : classement saisonnier (leaderboard)

## Contraintes

**Provenance des résultats**
- La seule source autorisée est l'événement `match.finished` de `match-svc` (`svc-match`). Il contient `match_id`, `mode`, `finished_at` et la liste des résultats (`player_id`, `score`).
- Le nouveau service ne doit pas lire le schéma `match` (`backend-rules` n° 2 : un service, un schéma).
- La livraison est « au moins une fois » (`svc-match`, `adr-outbox`). Il faut dédupliquer sur `match_id`.
- L'ordre n'est garanti que pour un même agrégat (`adr-outbox`).
- Le flux `nebula.events` repose sur NATS JetStream (`adr-flux-evenements`).
- Volumétrie : environ 40 parties terminées par seconde en pointe (`svc-match`).

**Stockage du classement**
- MariaDB 10.11 est la source de vérité, avec un schéma par service. Aucune jointure ni clé étrangère entre schémas (`db-mariadb`).
- Le classement a donc un schéma propriétaire, dans un service existant ou nouveau. La documentation ne dit pas lequel.
- Redis n'est jamais une source de vérité (`backend-rules` n° 6).
- Redis peut servir de projection. Le TTL standard est de 300 s au maximum. Un `ZSET` de classement peut aller jusqu'à 3 600 s, à condition qu'une tâche de reconstruction depuis MariaDB existe (`cache-redis`).
- Une valeur Redis fait au plus 64 Ko. Les clés suivent le format `{service}:{entité}:{identifiant}`.
- Après un commit, la clé est invalidée par `DEL`, pas réécrite.

**Accès par les serveurs de jeu**
- Tout passe par `gateway`, jamais directement par MariaDB ou Redis (`backend-rules` n° 1).
- Les nouvelles routes sont sous `/v2/`, en JSON, avec erreurs `application/problem+json`. La pagination se fait par curseur, 100 éléments au maximum par page (`api-conventions`).
- Limite de 50 requêtes par seconde et par jeton de serveur de jeu, puis `429` (`api-conventions`).
- Objectif de latence : p95 inférieur à 250 ms mesuré à `gateway` (`ops-observability`).
- Les appels entre services ont un délai maximal de 800 ms et au plus 2 tentatives (`backend-rules` n° 3).

**Écritures et transactions**
- La mise à jour du classement et l'événement éventuel sont écrits dans la même transaction, via une table `*_outbox` (`adr-outbox`, `backend-rules` n° 5).
- Transaction de 2 s au maximum, isolation `REPEATABLE READ`.
- Les verrous sur plusieurs lignes d'une même table sont pris par identifiant croissant.
- Toute requête exécutée plus de 10 fois par seconde doit être couverte par un index.
- Toute table a `created_at` et `updated_at`. Les migrations Flyway sont relues par un second développeur.
- Les endpoints qui modifient un état exigent `Idempotency-Key`, conservée 24 h.

**Données personnelles**
- Le classement ne stocke que `player_id`. Le pseudonyme est demandé à `profile-svc` à l'affichage (`data-privacy`).
- Sur `profile.deleted`, les données du joueur sont supprimées ou anonymisées sous 30 jours (`data-privacy`).

**Durée de conservation des saisons terminées**
- Aucune règle n'existe dans la documentation (voir « Informations manquantes »).
- Les seuls repères sont indirects. Les sauvegardes sont conservées 35 jours (`ops-backup`). Les lignes d'outbox publiées sont purgées après 7 jours (`adr-outbox`). Ils ne fixent pas une durée de conservation des classements.

## Composants et données impactés

- `match-svc` : producteur de `match.finished`, en principe inchangé.
- Un service propriétaire du classement, avec un nouveau schéma MariaDB.
  - Il consomme `match.finished`, de façon idempotente.
  - Il stocke les saisons et les scores par `player_id`.
- Redis : projection `ZSET` du classement, avec tâche de reconstruction.
- `gateway` : nouvelles routes `/v2/` en lecture pour les serveurs de jeu.
- `profile-svc` : fournit les pseudonymes et émet `profile.deleted`.
- Flux `nebula.events` (NATS JetStream) : consommation de `match.finished`.
- Observabilité : métriques préfixées par le nom du service, tableau de bord et alerte à 1 % d'erreurs sur 5 minutes.

## Risques de régression

- Une consommation non dédupliquée gonfle les scores, car la livraison est « au moins une fois ».
- Un TTL supérieur à 3 600 s, ou sans tâche de reconstruction, viole `cache-redis`.
- Un accès direct à la base `match` pour rattraper l'historique violerait `backend-rules` n° 2.
- Une charge de lecture des serveurs de jeu dépassant 50 requêtes par seconde par jeton entraîne des `429`.
- Les mises à jour de classement concurrentes risquent des interblocages si l'ordre des verrous n'est pas respecté.
- Une transaction de plus de 2 s est tuée par le superviseur.
- Une migration doit être rétrocompatible en blue/green (expand/contract, `ops-deploy`), sans bloquer le retour arrière en moins de 5 minutes.
- Stocker le pseudonyme violerait `data-privacy`.

## Plan d'implémentation

1. Trancher le service propriétaire et la durée de conservation. Un ADR est nécessaire en cas de dérogation aux règles.
2. Créer le schéma Flyway : saisons, scores par `player_id`, table de déduplication sur `match_id`, outbox, index adaptés.
3. Implémenter le consommateur `match.finished`, idempotent, avec les règles de verrouillage et un délai de transaction inférieur à 2 s.
4. Ajouter la projection Redis (`ZSET`, TTL de 3 600 s au maximum) et sa tâche de reconstruction depuis MariaDB. Invalider par `DEL`.
5. Exposer `GET /v2/...` via `gateway` avec pagination par curseur (100 éléments par page), résolution des pseudonymes via `profile-svc` et traitement de `profile.deleted`.
6. Tests (`qa-testing`) :
   - intégration Testcontainers MariaDB ;
   - contrat Pact ;
   - test de charge si le trafic dépasse 20 requêtes par seconde ;
   - couverture du domaine de 80 % au minimum ;
   - tests de concurrence en parallèle.
7. Livraison derrière un drapeau `flagd` désactivé par défaut, les mardis et jeudis de 10 h à 16 h. Mettre en place le tableau de bord et l'alerte.

**Informations manquantes :** durée de conservation des classements des saisons terminées (absente) ; définition d'une saison (durée, calendrier, bascule) ; formule de calcul du classement à partir de `score` ; service propriétaire du classement ; reprise de l'historique des parties passées ; gestion des modes de jeu (classement par mode ou global) ; trafic attendu des serveurs de jeu sur ce nouvel endpoint.