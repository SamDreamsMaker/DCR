# Note de cadrage : classement saisonnier (leaderboard)

## Contraintes

- **Provenance des résultats** : uniquement l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste `player_id`/`score`), « seule source autorisée » (svc-match). Pas de lecture du schéma `match` (« un service, un schéma », backend-rules n°2), ni de l'entrepôt analytique (jamais source d'une fonctionnalité en jeu, data-analytics).
- **Livraison** au moins une fois : dédupliquer sur `match_id` (svc-match, adr-outbox) ; ordre garanti seulement par agrégat (adr-outbox). Pointe : environ 40 parties terminées par seconde (svc-match).
- **Stockage** : MariaDB 10.11 InnoDB, source de vérité ; Redis cache uniquement (cache-redis, backend-rules n°6). Un ZSET de classement peut avoir un TTL jusqu'à 3 600 s (sinon 300 s maximum) si une tâche de reconstruction depuis MariaDB existe ; clés `{service}:{entité}:{identifiant}`, `DEL` après commit, valeur 64 Ko maximum. Redis n'est pas sauvegardé (ops-backup).
- **MariaDB** (db-mariadb) : transaction 2 s maximum, verrous par identifiant croissant, pas de jointure ni clé étrangère inter-schémas, `created_at`/`updated_at`, index pour toute requête au-delà de 10/s, migrations Flyway `V<année><mois><jour>_<n>__description.sql` relues par un second développeur. Migrations rétrocompatibles expand/contract (ops-deploy).
- **Lecture par les serveurs de jeu** : via `gateway` seulement (backend-rules n°1), mTLS et JWT de 15 min ; route sous `/v2/`, pluriel anglais, pagination par curseur (100 éléments maximum), 50 req/s par jeton (429), `application/problem+json`, identifiants opaques (api-conventions). Portée déclarée ; toute nouvelle portée va dans `gateway/scopes.yaml`, validée par la sécurité ; joueur passé dans le chemin ou le corps (api-auth).
- **Qualité** : p95 < 250 ms à `gateway`, tableau de bord et alerte à 1 % d'erreurs sur 5 min (ops-observability) ; Testcontainers, Pact, test de charge au-delà de 20 req/s, test parallèle des règles de concurrence, couverture domaine 80 % (qa-testing).
- **Données personnelles** : stocker `player_id`, pas le pseudonyme (demandé à `profile-svc`) ; suppression ou anonymisation sous 30 jours après `profile.deleted` (data-privacy) ; aucun pseudonyme dans les journaux (ops-observability).
- **Transverses** : dates UTC (adr-dates-utc), ULID (adr-identifiants-ulid), `schema_version` sur tout événement émis (adr-schema-evenements). Drapeau `flagd` `<service>.<fonctionnalité>` désactivé par défaut, mises en production mardi et jeudi 10 h-16 h, retour arrière sous 5 min, drapeau retiré sous 60 jours (ops-deploy, adr-flags).
- **Conservation des saisons terminées** : aucune valeur dans la documentation consultée.

## Composants et données impactés

- `match-svc` (émetteur, inchangé a priori), `outbox-relay` et flux `nebula.events`, `gateway` (route, `scopes.yaml`), `profile-svc` (pseudonymes, `profile.deleted`).
- Stockage du classement : tables MariaDB (score par saison et `player_id`, `match_id` déjà traités) dans le schéma du service propriétaire, plus projection Redis facultative. Ce propriétaire (nouveau service ou `match-svc`) n'est pas documenté.

## Risques de régression

- Double comptage en cas de rejeu, ordre non garanti : agrégation idempotente indispensable.
- Écritures concurrentes sur la même ligne joueur à 40 parties/s : interblocages sans ordre de verrouillage, transactions de plus de 2 s tuées.
- Si hébergé dans `match-svc` : contention avec le flux des parties et migration du schéma `match` en blue/green.
- Redis : TTL hors exception, réécriture au lieu de `DEL`, ZSET volumineux face à la limite de 64 Ko (applicabilité à un ZSET non précisée).
- `gateway` : limite de 50 req/s par jeton ; nouvelle portée bloquante tant que la sécurité ne l'a pas validée.
- Outbox purgée après 7 jours (adr-outbox) : aucun rattrapage historique par ce canal.
- Suppression de compte : retrait du joueur des classements, saisons terminées comprises.

## Plan d'implémentation

1. Trancher le service propriétaire (ADR si dérogation) ; fixer saison, formule de score, égalités.
2. Migration Flyway « expand » (tables saison, scores, matchs traités).
3. Consommateur de `match.finished` : déduplication sur `match_id`, transaction courte, verrous par `player_id` croissant.
4. Route `/v2/` paginée, portée à faire valider, contrat Pact ; ZSET avec tâche de reconstruction.
5. Traitement de `profile.deleted` ; pseudonymes via `profile-svc`.
6. Tests (Testcontainers, concurrence, charge), métriques, tableau de bord, alerte.
7. Livraison derrière drapeau `flagd`, mardi ou jeudi.

Informations manquantes : durée de conservation des classements des saisons terminées (ni les 35 jours de ops-backup ni les 24 mois de data-analytics ne la fixent) ; service propriétaire ; durée et calendrier des saisons ; formule de classement et égalités ; classement par mode ou global ; amorçage de l'historique ; nom de la portée dédiée.
