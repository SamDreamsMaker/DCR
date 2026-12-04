# Note de cadrage : échange d'objets (trade) dans `inventory-svc`

## Contraintes

- **Invariants** (`services/inventaire.md`) : un seul propriétaire par exemplaire à tout instant ; `locked = 1` interdit vente et cession ; 500 exemplaires maximum par joueur (échange 1 contre 1 : compteurs inchangés).
- **Anti-triche** (`securite/anti-triche.md`) : le backend fait autorité, propriétaires vérifiés en base ; ligne `economy_audit` (qui, quoi, quand, clé d'idempotence) dans la même transaction, conservée 400 jours ; 20 transferts par joueur et par heure, sinon `429` + `TRANSFER_RATE_LIMITED` ; compte de moins de 72 heures exclu (donneur comme receveur).
- **Architecture** (`architecture/regles-backend.md`) : serveurs de jeu sans accès direct à MariaDB/Redis, tout passe par `gateway` ; un service, un schéma ; appels entre services via `gateway`, 800 ms, 2 tentatives ; `Idempotency-Key` obligatoire, conservée 24 h ; état et événement dans la même transaction.
- **MariaDB** (`data/mariadb.md`) : REPEATABLE READ ; transaction ≤ 2 s ; verrous `FOR UPDATE` par identifiant croissant ; ni jointure ni clé étrangère entre schémas ; migrations Flyway relues par un second développeur.
- **Événements** (`adr-007`, `adr-010`) : `inventory_outbox`, relais toutes les 500 ms, livraison au moins une fois, ordre garanti seulement par agrégat, purge à 7 jours, champ `schema_version`.
- **Cache** (`data/redis.md`) : clé `inventory:player:{playerId}` ; `DEL` après commit, jamais de réécriture ; TTL ≤ 300 s (existant : 60 s).
- **API** (`api/conventions.md`, `api/authentification.md`, ADR-004/005) : nouvelle route sous `/v2/`, erreurs `application/problem+json` à `code` stable, réponse = état résultant, ULID, dates UTC ; 50 requêtes/s par jeton ; joueurs transmis dans chemin ou corps, jamais déduits du jeton ; toute nouvelle portée dans `gateway/scopes.yaml`, validée par la sécurité (existante : `inventory:write`).
- **Exploitation** (`ops/observabilite.md`, `ops/deploiement.md`, ADR-011) : p95 < 250 ms à `gateway` ; métriques préfixées `inventory_` ; logs avec `player_id` uniquement ; alerte à 1 % d'erreurs sur 5 min ; drapeau `flagd` désactivé par défaut, supprimé ≤ 60 jours après activation complète ; migrations expand/contract ; mises en production mardi/jeudi, 10 h à 16 h ; retour arrière < 5 min.
- **Tests** (`qualite/tests.md`) : MariaDB réelle (Testcontainers), Pact, charge si > 20 req/s, couverture domaine ≥ 80 %, test de concurrence à deux requêtes parallèles.

## Composants et données impactés

- `inventory-svc` : `item_instances` (`owner_player_id` de deux lignes), `inventory_outbox`, `economy_audit`, nouvel endpoint.
- `gateway` : route, portée, limite de débit.
- Redis : clés des deux joueurs.
- `profile-svc` : seulement si l'ancienneté de compte (72 h) est lue chez lui.
- Consommateurs des événements `inventory.item_granted` et `inventory.item_removed`.

## Risques de régression

- **Cache** (« première source de régressions », `services/inventaire.md`) : clé oubliée, ou `DEL` en échec après commit (données périmées jusqu'à 60 s).
- **Interblocage** : verrouiller A puis B plutôt que par identifiant croissant.
- **Transaction > 2 s** tuée par le superviseur.
- **Concurrence/idempotence** : même exemplaire dans deux échanges ; rejeu d'une même `Idempotency-Key`.
- **Événements** : réutiliser `item_granted`/`item_removed` peut fausser des consommateurs (livraison au moins une fois).
- **Blue/green** : migration non rétrocompatible ; **quota** 20/heure mal incrémenté.
- **RGPD** : `economy_audit` conservée 400 jours face à la suppression sous 30 jours (`data/donnees-personnelles.md`).

## Plan d'implémentation

1. Trancher les points ouverts (événement, quota, route) ; ADR si dérogation.
2. Migration Flyway expand rétrocompatible (`economy_audit` si absente).
3. Domaine : propriété, `locked`, 72 h, quota 20/h.
4. Transaction unique : verrous par id croissant, deux changements de propriétaire, audit, outbox ; commit puis `DEL` des deux clés.
5. Endpoint `/v2/` : `Idempotency-Key`, `problem+json`, portée.
6. Drapeau flagd désactivé par défaut (nom proposé : `inventory.trading`).
7. Tests : intégration, Pact, concurrence, charge si requis.
8. Métriques, tableau de bord, alerte.
9. Mise en production mardi/jeudi, puis retrait du drapeau ≤ 60 jours.

Informations manquantes : forme de la route et de la portée ; événement de trade (nouveau ou `item_removed` + `item_granted`) ; un échange vaut-il 1 ou 2 transferts, pour A et B ; schéma propriétaire et colonnes exactes de `economy_audit` ; source de l'ancienneté de compte (`profile-svc` ne documente aucune date de création) ; consentement de B ; trafic attendu ; consommateurs des événements `inventory.*` ; articulation audit 400 jours / RGPD 30 jours ; interaction avec le remboursement boutique de 14 jours.
