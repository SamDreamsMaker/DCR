# Note de cadrage : classement saisonnier des joueurs

Résultats : événement `match.finished` uniquement. Stockage : MariaDB (vérité) et projection Redis ZSET. Conservation des saisons terminées : non documentée.

## Contraintes

- **Source** : `match.finished` (`match_id`, `mode`, `finished_at`, `player_id`/`score`) est « la seule source autorisée » pour les autres services (services/matchmaking.md) ; pas de lecture du schéma `match` (« un service, un schéma », architecture/regles-backend.md, règle 2). Le `rank` n'y figure pas.
- **Livraison** : au moins une fois, dédupliquer sur `match_id` (matchmaking.md, ADR-007) ; ordre garanti seulement par agrégat (ADR-007).
- **Stockage** : MariaDB 10.11, schéma propre. Redis n'est jamais source de vérité (règle 6). ZSET : TTL jusqu'à 3 600 s (sinon 300 s) seulement si une tâche de reconstruction depuis MariaDB existe ; valeur ≤ 64 Ko ; `DEL` après commit ; ni `MULTI` ni `WATCH` (data/redis.md). Redis n'est pas sauvegardé (ops/sauvegardes.md).
- **MariaDB** : transaction ≤ 2 s ; verrous multi-lignes par identifiant croissant ; aucune jointure inter-schémas ; Flyway ; requête > 10/s indexée (data/mariadb.md).
- **Accès serveurs de jeu** : uniquement via `gateway`, jamais Redis ni MariaDB (règle 1) ; REST, OpenAPI 3.1 (ADR-003) ; route `/v2/`, curseur, 100 éléments maximum, 50 req/s par jeton (api/conventions.md) ; nouvelle portée dans `gateway/scopes.yaml`, validée par l'équipe sécurité (api/authentification.md).
- **Conservation des saisons terminées : aucune durée documentée.** Les valeurs voisines ne s'y appliquent pas : sauvegardes 35 jours (ops/sauvegardes.md), événements bruts 24 mois (data/analytique.md), outbox 7 jours (ADR-007).
- **RGPD** : stocker `player_id` seulement ; pseudonyme demandé à `profile-svc` à l'affichage ; suppression ou anonymisation sous 30 jours après `profile.deleted` (data/donnees-personnelles.md) ; pseudonyme absent des journaux (ops/observabilite.md).
- **Conventions** : Go 1.22 (ADR-001), UTC (ADR-004), ULID (ADR-005).
- **Livraison** : drapeau flagd désactivé par défaut, migrations expand/contract, production mardi et jeudi de 10 h à 16 h (ops/deploiement.md).
- **Qualité** : Testcontainers, Pact, test de charge au-delà de 20 req/s, couverture domaine 80 %, test de concurrence parallèle (qualite/tests.md) ; p95 < 250 ms, alerte à 1 % d'erreurs sur 5 min (ops/observabilite.md).

## Composants et données impactés

- Nouveau service (nom non défini), son schéma MariaDB ; outbox seulement s'il publie des événements (ADR-007, `schema_version` selon ADR-010).
- `nebula.events` (NATS JetStream, ADR-014) ; `match-svc` non modifié.
- `gateway` : route et portée. Redis : clés ZSET `{service}:{entité}:{identifiant}`.
- `profile-svc` : pseudonymes (appel via `gateway`, 800 ms, 2 tentatives maximum, règle 3) et `profile.deleted`.
- Volumétrie : environ 40 parties terminées par seconde en pointe (matchmaking.md) ; effectif par partie non consulté.

## Risques de régression

- Doublon de `match.finished` : double comptage.
- Événements tardifs à la frontière de saison : attribuer selon `finished_at` en UTC.
- Cache : `DEL` oublié (« première source de régressions » pour l'inventaire, services/inventaire.md) ; TTL hors exception ; ZSET > 64 Ko.
- Interblocages sans verrouillage croissant ; transaction tuée au-delà de 2 s.
- Migration non rétrocompatible bloquant le retour arrière en 5 minutes (deploiement.md).
- Pseudonyme stocké ou journalisé ; suppression RGPD ignorant les saisons terminées.
- `429` au-delà de 50 req/s par jeton.

## Plan d'implémentation

1. Trancher les informations manquantes.
2. Migration Flyway (expand) et service Go : consommateur idempotent sur `match_id`, saison selon `finished_at`.
3. Projection ZSET (TTL ≤ 3 600 s), `DEL` après commit, tâche de reconstruction.
4. Route `GET /v2/...` via `gateway`, nouvelle portée, curseur, OpenAPI, Pact.
5. Pseudonymes via `profile-svc` ; traitement de `profile.deleted` sous 30 jours.
6. Tests, métriques, tableau de bord, alerte.
7. Livraison derrière drapeau, mardi ou jeudi de 10 h à 16 h.

Informations manquantes : durée de conservation des classements des saisons terminées ; définition d'une saison (durée, dates, remise à zéro) ; barème à partir de `score` ; périmètre (modes, régions) ; rétention du flux `nebula.events` (rattrapage impossible à évaluer) ; effectif par partie ; nom du service et de la portée ; fraîcheur tolérée.
