# Note de cadrage : classement saisonnier des joueurs

## Contraintes

- **Origine des résultats** : uniquement l'événement `match.finished` (`match_id`, `mode`, `finished_at`, résultats `player_id`/`score`), « seule source autorisée » (services/matchmaking.md). Pas de lecture du schéma `match` (architecture/regles-backend.md, règle 2) ni de l'entrepôt analytique, jamais source d'une fonctionnalité en jeu (data/analytique.md).
- **Livraison** au moins une fois : dédoublonnage sur `match_id` (matchmaking.md, ADR-007) ; ordre garanti seulement par agrégat (ADR-007).
- **Stockage** : source de vérité dans MariaDB 10.11, schéma propre au service propriétaire (règle 2 ; data/mariadb.md). Redis = cache, jamais source de vérité (règle 6). Exception : un ZSET de projection peut avoir un TTL de 3 600 s maximum (300 s pour les autres clés), si une tâche de reconstruction depuis MariaDB existe (data/redis.md). Redis n'est pas sauvegardé (ops/sauvegardes.md). Clé `{service}:{entité}:{identifiant}`, valeur ≤ 64 Ko, pas de `MULTI`/`WATCH`.
- **Consultation** : serveurs de jeu uniquement via `gateway` (règle 1) ; route neuve sous `/v2/`, pagination par curseur de 100 éléments max, 50 req/s par jeton (api/conventions.md). Nouvelle portée dans `gateway/scopes.yaml`, validée par la sécurité (api/authentification.md). p95 < 250 ms, alerte à 1 % d'erreurs sur 5 min (ops/observabilite.md).
- **MariaDB** : transaction ≤ 2 s, verrous par identifiant croissant, index pour toute requête > 10/s, aucune jointure entre schémas (data/mariadb.md). ULID (ADR-005), UTC (ADR-004), `schema_version` sur tout événement émis (ADR-010).
- **Données personnelles** : seul `player_id` est stocké ; le pseudonyme est demandé à `profile-svc` à l'affichage, via `gateway`, 800 ms, 2 tentatives (data/donnees-personnelles.md, règle 3). Sur `profile.deleted`, suppression ou anonymisation sous 30 jours.
- **Livraison** : migrations expand/contract en deux livraisons, drapeau flagd désactivé par défaut, retiré 60 jours après activation complète, production mardi et jeudi 10 h–16 h (ops/deploiement.md, ADR-011).
- **Tests** : Testcontainers MariaDB, Pact, charge si > 20 req/s, couverture domaine ≥ 80 %, test parallèle du dédoublonnage (qualite/tests.md).
- **Conservation des saisons terminées : non documentée.** Valeurs voisines, aucune applicable : purges de tables de 30 à 180 jours (data/schemas/*), entrepôt 24 mois (analytique.md), sauvegardes 35 jours, `economy_audit` 400 jours (securite/anti-triche.md, transferts seulement). Le délai RGPD de 30 jours vaut aussi pour les anciennes saisons.

## Composants et données impactés

- `match-svc` : émetteur, inchangé si l'événement suffit (`rank` existe dans `match_results`, pas dans l'événement).
- Service propriétaire (non désigné) : schéma de classements par saison, table de dédoublonnage `match_id`, éventuelle outbox.
- Flux `nebula.events` : nouveau consommateur. `gateway` : route et portée. `profile-svc` : pseudonymes, `profile.deleted`. Redis (ZSET), flagd, Prometheus.
- Volumétrie : environ 40 parties/s en pointe (matchmaking.md) ; effectifs de 5 à 8 joueurs (gameplay/modes, trois modes sur six consultés) : environ 200 à 320 mises à jour de joueurs par seconde (estimation).

## Risques de régression

- Double comptage si le dédoublonnage et la mise à jour ne sont pas dans la même transaction ; en blue/green, deux versions coexistent (ops/deploiement.md).
- Interblocages : une partie touche plusieurs joueurs ; respecter l'ordre croissant et les 2 s.
- Redis : classement potentiellement périmé jusqu'à 1 h ; articulation entre « invalidation par `DEL`, pas de réécriture » et une projection ZSET non précisée ; le cache d'inventaire est déjà la première source de régressions (services/inventaire.md).
- Modifier `match.finished` (ajout de `rank`) toucherait les autres consommateurs (ADR-010).
- Suppression de compte oubliée dans les classements archivés.

## Plan d'implémentation

1. Trancher (ADR si dérogation aux règles) : propriétaire, définition de saison, règle de calcul, conservation.
2. Migration Flyway (phase expand) : tables de classement et de dédoublonnage.
3. Consommateur idempotent de `match.finished` : dédoublonnage et mise à jour atomiques, verrous croissants.
4. Projection Redis (TTL ≤ 3 600 s) et tâche de reconstruction depuis MariaDB.
5. Route `/v2/` paginée, portée, pseudonymes via `profile-svc`, contrat Pact.
6. Traitement de `profile.deleted` ; clôture de saison et purge selon la décision 1.
7. Tests, métriques, alerte, drapeau flagd ; mise en production mardi ou jeudi.

Informations manquantes : durée de conservation des saisons terminées ; définition d'une saison (dates, durée, partie à cheval, remise à zéro) ; règle de calcul du classement et modes pris en compte ; service propriétaire ; trafic attendu de la route ; nom de la portée ; application des 64 Ko à un ZSET entier.
