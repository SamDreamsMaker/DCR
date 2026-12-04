# Note de cadrage : classement saisonnier (leaderboard)

## Contraintes
- **Origine des résultats** : uniquement l'événement `match.finished` (`match_id`, `mode`, `finished_at`, résultats `player_id`/`score`), « seule source autorisée » (svc-match). Livraison au moins une fois : déduplication sur `match_id` obligatoire (svc-match, adr-outbox). Lecture du schéma `match` interdite (backend-rules n°2 ; db-mariadb : aucune jointure entre schémas).
- **Stockage** : MariaDB 10.11 comme source de vérité, dans le schéma du service propriétaire. Redis uniquement en projection : `ZSET` avec TTL jusqu'à 3 600 s (300 s sinon), à condition qu'une tâche de reconstruction depuis MariaDB existe (cache-redis) ; Redis jamais source de vérité (backend-rules n°6).
- **Accès des serveurs de jeu** : uniquement via `gateway` (backend-rules n°1), mTLS + JWT de 15 minutes ; toute nouvelle portée va dans `gateway/scopes.yaml`, validée par l'équipe sécurité ; joueur transmis dans le chemin ou le corps, jamais déduit du jeton (api-auth).
- **API** : route sous `/v2/`, REST/JSON, erreurs `application/problem+json`, pagination par curseur à 100 éléments maximum, 50 req/s par jeton (429 au-delà) (api-conventions) ; contrat OpenAPI 3.1 (adr-rest) ; p95 < 250 ms mesuré à `gateway` (ops-observability).
- **Base** : transaction ≤ 2 s, `REPEATABLE READ`, verrous par identifiant croissant, index pour toute requête > 10/s, `created_at`/`updated_at`, migrations Flyway relues par un second développeur (db-mariadb) ; migrations rétrocompatibles (ops-deploy).
- **Événements éventuels** : écrits dans `*_outbox` dans la même transaction (adr-outbox), avec `schema_version` (adr-schema-evenements) ; dates en UTC (adr-dates-utc) ; ULID (adr-identifiants-ulid).
- **RGPD** : stocker `player_id`, jamais `display_name` (demandé à `profile-svc` à l'affichage) ; sur `profile.deleted`, suppression ou anonymisation sous 30 jours (data-privacy), saisons terminées comprises.
- **Livraison** : drapeau flagd `<service>.<fonctionnalité>` désactivé par défaut, retiré au plus tard 60 jours après activation complète (adr-flags, ops-deploy) ; mises en production mardi et jeudi, 10 h–16 h .

## Composants et données impactés
- `match-svc` : producteur de `match.finished`, environ 40 parties terminées par seconde en pointe ; son schéma reste inchangé.
- Service hébergeant le classement : non désigné par la documentation. Nouveau schéma MariaDB (saisons, scores par joueur, éventuelle outbox) et projection Redis.
- `gateway` : nouvelle route `/v2/`, nouvelle portée dans `scopes.yaml`.
- `outbox-relay` et flux `nebula.events` (NATS JetStream) : un consommateur supplémentaire.
- `profile-svc` : pseudonymes et événement `profile.deleted`.
- Supervision : métriques, tableau de bord, alerte (erreurs 1 % sur 5 minutes).

## Risques de régression
- Double comptage des scores sans déduplication sur `match_id` (ordre garanti seulement par agrégat).
- Quota de 50 req/s « par jeton » : des lectures fréquentes de classement risquent de provoquer des `429` sur les appels existants (inférence à confirmer).
- Mises à jour concentrées en pointe : verrous, interblocages, transactions de plus de 2 s tuées.
- Classement périmé jusqu'à 1 h si la projection Redis n'est pas invalidée ou reconstruite ; un TTL > 300 s hors classement est interdit.
- Migration non rétrocompatible : blocage du blue/green ou du retour arrière.
- Données personnelles résiduelles dans les saisons archivées.

## Plan d'implémentation
1. Combler les informations manquantes.
2. Migration Flyway « expand » (tables, index, outbox éventuelle).
3. Consommateur idempotent de `match.finished` : déduplication, transactions courtes, ordre de verrouillage.
4. Projection Redis (`ZSET`, TTL ≤ 3 600 s) et tâche de reconstruction depuis MariaDB.
5. Endpoint de lecture `/v2/`, portée, contrat OpenAPI et tests Pact ; `player_id` seul, pseudonymes via `profile-svc`.
6. Clôture de saison, conservation selon la décision à prendre, traitement de `profile.deleted`.
7. Tests : Testcontainers MariaDB, couverture domaine ≥ 80 %, concurrence en parallèle, charge si trafic > 20 req/s.
8. Métriques, tableau de bord, alerte ; livraison derrière drapeau dans la fenêtre mardi/jeudi.

Informations manquantes : durée de conservation des classements des saisons terminées (aucune dans la documentation consultée ; les durées voisines, outbox 7 jours, clé d'idempotence 24 h, événements bruts de l'entrepôt 24 mois, suppression RGPD 30 jours, ne la définissent pas) ; service et schéma propriétaires ; définition des saisons ; formule de classement et départage ; nombre de joueurs par partie ; nom de la portée (nouvelle ou `match:read`) ; rétention de `nebula.events` pour un rattrapage historique.
