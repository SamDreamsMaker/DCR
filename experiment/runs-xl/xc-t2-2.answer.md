# Note de cadrage : classement saisonnier

## Contraintes

**Origine des résultats**
- Seule source autorisée : l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste `player_id`/`score`) (svc-match). Pas de lecture du schéma `match` (backend-rules, règle 2 ; db-mariadb : aucune jointure ni clé étrangère entre schémas). `rank` n'est pas dans l'événement.
- Livraison au moins une fois : dédupliquer sur `match_id` (svc-match, adr-outbox). Ordre garanti seulement par agrégat (adr-outbox). Pointe : 40 parties terminées/s (svc-match).

**Stockage**
- Source de vérité : MariaDB 10.11, schéma propre au service propriétaire (arch-overview, backend-rules 2). Redis n'est jamais source de vérité (backend-rules 6) ; un ZSET de classement peut avoir un TTL jusqu'à 3 600 s (sinon 300 s) si une tâche de reconstruction depuis MariaDB existe (cache-redis). Redis n'est pas sauvegardé (ops-backup).
- Service propriétaire non défini : arch-overview ne liste que `inventory-svc`, `profile-svc`, `match-svc`.

**Conservation des saisons terminées** : aucune durée documentée. Repères non applicables : sauvegardes 35 jours (ops-backup), événements bruts de l'entrepôt 24 mois (data-analytics), purge outbox 7 jours (adr-outbox).

**Accès par les serveurs de jeu**
- Uniquement via `gateway` (backend-rules 1) ; appels entre services : 800 ms max, 2 tentatives max (règle 3).
- Nouvelle route sous `/v2/`, curseur 100 éléments max, `problem+json`, 50 req/s par jeton puis `429` (api-conventions).
- mTLS + JWT 15 min ; aucune portée « classement » n'existe : à ajouter dans `gateway/scopes.yaml`, validée par l'équipe sécurité (api-auth).

**Transverses**
- MariaDB : transaction ≤ 2 s, verrous par identifiant croissant, `created_at`/`updated_at`, migrations Flyway relues par un second développeur, index pour toute requête > 10/s (db-mariadb) ; migrations expand/contract (ops-deploy).
- UTC (adr-dates-utc), ULID (adr-identifiants-ulid), `schema_version` sur tout nouvel événement (adr-schema-evenements).
- RGPD : pseudonyme jamais stocké hors `profile-svc`, seulement `player_id` ; suppression/anonymisation sous 30 jours après `profile.deleted` (data-privacy) ; aucune donnée personnelle dans les journaux (ops-observability).
- Drapeau flagd `<service>.<fonctionnalité>`, désactivé par défaut, retiré ≤ 60 jours après activation complète (adr-flags) ; mises en production mardi/jeudi 10 h–16 h (ops-deploy).
- p95 < 250 ms à `gateway`, tableau de bord et alerte à 1 % d'erreurs sur 5 min (ops-observability) ; Testcontainers MariaDB, Pact, test de charge si > 20 req/s, couverture domaine 80 %, test parallèle de l'idempotence (qa-testing).

## Composants et données impactés

- `match-svc` : producteur de `match.finished`, sans changement attendu.
- Service propriétaire (à décider) : nouveau schéma MariaDB (scores par saison et joueur, `match_id` déjà traités), consommateur de `nebula.events` (NATS JetStream, adr-flux-evenements), outbox si des événements sont émis (backend-rules 5).
- Redis : ZSET nommé `{service}:{entité}:{identifiant}`, valeur ≤ 64 Ko (cache-redis).
- `gateway` : route, portée, `scopes.yaml`.
- `profile-svc` : pseudonymes, `profile.deleted`.
- Serveurs Unreal (Pact), flagd, Prometheus.

## Risques de régression

- Double comptage sans déduplication sur `match_id` ; calcul à rendre indépendant de l'ordre (déduction).
- Charge d'écriture : 40 parties/s fois le nombre de joueurs (non documenté) ; transaction > 2 s tuée, interblocages si l'ordre de verrouillage est ignoré.
- Redis : TTL > 3 600 s, reconstruction absente ; un gros ZSET peut dépasser 64 Ko (à vérifier).
- Latence : pseudonymes via `profile-svc` pour 100 lignes par page face au p95 de 250 ms (estimation).
- RGPD : conserver des saisons terminées peut contredire la suppression sous 30 jours.
- Rupture Pact, portée refusée, migration bloquant le retour arrière (5 min, ops-deploy).

## Plan d'implémentation

1. Trancher le service propriétaire (ADR si dérogation) ; obtenir les règles de saison, de calcul et de conservation.
2. Migration Flyway « expand » : saisons, scores, `match_id` traités, index.
3. Consommateur `match.finished` : mise à jour et déduplication dans une transaction de moins de 2 s.
4. Projection Redis (TTL ≤ 3 600 s) et tâche de reconstruction.
5. Route `/v2/`, portée, tests Pact ; pseudonymes via `profile-svc` ; `profile.deleted`.
6. Métriques, tableau de bord, alerte, drapeau flagd ; tests d'intégration, de charge, de concurrence.
7. Mise en production mardi ou jeudi 10 h–16 h, drapeau désactivé.

Informations manquantes : durée de conservation des classements des saisons terminées ; service et schéma propriétaires ; définition d'une saison (durée, bornes, remise à zéro) ; formule de classement et modes comptés ; joueurs par partie ; trafic de lecture ; nom de la portée.
