# Note de cadrage : classement saisonnier

## Contraintes

- **Provenance des résultats** : l'événement `match.finished` de `match-svc` (`match_id`, `mode`, `finished_at`, liste `player_id`/`score`) est « la seule source autorisée » pour les autres services (services/matchmaking.md). Lire le schéma `match` est interdit : un service « ne lit ni n'écrit dans le schéma d'un autre » (architecture/regles-backend.md, règle 2). Livraison au moins une fois : dédupliquer sur `match_id` (matchmaking.md, adr-007-outbox.md). Pointe : environ 40 parties terminées par seconde. L'événement ne porte que `score`, pas `rank`.
- **Stockage** : source de vérité durable en MariaDB 10.11, dans le schéma du service porteur (vue-ensemble.md, règle 2). Redis n'est qu'un cache ; exception : un `ZSET` de classement peut avoir un TTL de 3 600 s (300 s sinon), si une tâche de reconstruction depuis MariaDB existe ; clé `{service}:{entité}:{identifiant}` ; valeur de 64 Ko au plus ; invalidation par `DEL` après commit, sans réécriture (data/redis.md). Redis n'est pas sauvegardé (ops/sauvegardes.md).
- **Conservation des saisons terminées : non documentée.** Repères non applicables d'office : événements bruts 24 mois (data/analytique.md), sauvegardes 35 jours (ops/sauvegardes.md), `economy_audit` 400 jours (securite/anti-triche.md).
- **Accès des serveurs de jeu** : uniquement via `gateway`, jamais MariaDB ni Redis (règle 1). Route nouvelle sous `/v2/` (`/v1/` gelé), ressource au pluriel en anglais, curseur, 100 éléments par page, 50 requêtes/s par jeton (api/conventions.md). Joueur dans le chemin ou le corps, jamais déduit du jeton ; nouvelle portée dans `gateway/scopes.yaml`, validée par l'équipe sécurité (api/authentification.md). Endpoint modifiant : `Idempotency-Key`, conservée 24 h.
- **RGPD** : seul `player_id` est stocké ; le pseudonyme est demandé à `profile-svc` à l'affichage ; suppression ou anonymisation sous 30 jours après `profile.deleted` (data/donnees-personnelles.md). Journaux sans pseudonyme (ops/observabilite.md).
- **MariaDB** : transaction de 2 s au plus, verrous par identifiant croissant, ni jointure ni clé étrangère inter-schémas, `created_at`/`updated_at`, Flyway, pas de procédure stockée, index au-delà de 10 requêtes/s (data/mariadb.md). Dates en UTC (adr-004), identifiants ULID (adr-005).
- **Livraison** : blue/green, migrations expand/contract en deux livraisons, drapeau flagd désactivé par défaut, mises en production mardi et jeudi de 10 h à 16 h, retour arrière en moins de 5 minutes (ops/deploiement.md) ; drapeau `<service>.<fonctionnalité>`, retiré 60 jours au plus après activation complète (adr-011-flagd.md). p95 inférieur à 250 ms, alerte à 1 % d'erreurs sur 5 minutes (observabilite.md). Tests : Testcontainers, Pact, charge au-delà de 20 requêtes/s, couverture domaine de 80 %, tests parallèles d'idempotence (qualite/tests.md).

## Composants et données impactés

- `match-svc`, `outbox-relay`, flux `nebula.events` (NATS JetStream, adr-014) : producteur, a priori inchangé.
- Porteur du classement (nouveau service ou extension) : non tranché. Nouveau schéma MariaDB : scores par saison et joueur, table des `match_id` traités, éventuelle `*_outbox`.
- Redis : un `ZSET` par saison.
- `gateway` : routes, portée, OpenAPI 3.1 (adr-003-rest.md).
- `profile-svc` : `GET /v2/players/{playerId}` (services/profil.md), événement `profile.deleted`.

## Risques de régression

- Un `DEL` à chaque écriture sur un `ZSET`, à environ 40 parties/s, forcerait des reconstructions continues (inférence).
- Doublon de `match.finished` sans déduplication : double comptage.
- Pseudonymes : seul un endpoint unitaire est documenté ; une page de 100 entrées multiplierait les appels, bornés à 800 ms et 2 tentatives (règle 3) (inférence).
- Coexistence blue/green de deux versions du consommateur.
- Oubli de `profile.deleted` : non-conformité RGPD.

## Plan d'implémentation

1. Trancher porteur, saison, formule, conservation.
2. Migration Flyway (expand) et drapeau flagd.
3. Consommateur `match.finished` idempotent, transaction de 2 s au plus.
4. `ZSET` avec TTL d'au plus 3 600 s et tâche de reconstruction.
5. Routes `/v2/`, portée, OpenAPI, tests Pact.
6. Traitement de `profile.deleted` ; purge des saisons selon la conservation décidée.
7. Métriques, alerte, test de charge ; mise en production mardi ou jeudi.

Informations manquantes : durée de conservation des classements de saisons terminées ; définition de la saison (durée, bornes, modes comptés) ; formule de classement et départage ; service porteur ; nombre de joueurs par partie et taille du classement face aux 64 Ko ; portée requise (nouvelle ou `match:read`) ; endpoint groupé de pseudonymes.
