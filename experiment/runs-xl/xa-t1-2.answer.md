# Note de cadrage : échange d'objets entre deux joueurs (trade)

## Contraintes
- `services/inventaire.md` : un seul propriétaire par exemplaire à tout instant ; `locked = 1` interdit la cession ; 500 exemplaires maximum par joueur ; cache `inventory:player:{playerId}` de 60 s, toute écriture invalide la clé de chaque joueur touché (donc A et B).
- `architecture/regles-backend.md` : serveurs de jeu sans accès direct aux données (tout passe par `gateway`) ; un service, un schéma ; appels inter-services via `gateway`, 800 ms, 2 tentatives ; `Idempotency-Key` obligatoire, conservée 24 h ; état et événement dans la même transaction.
- `securite/anti-triche.md` : le backend fait autorité ; ligne `economy_audit` (qui, quoi, quand, clé d'idempotence) dans la même transaction, conservée 400 jours ; 20 transferts par joueur et par heure, sinon `429` `TRANSFER_RATE_LIMITED` ; compte de moins de 72 heures : ni donner ni recevoir.
- `data/mariadb.md` : `REPEATABLE READ` ; transaction de 2 s maximum ; `SELECT ... FOR UPDATE` par identifiant croissant ; ni procédure stockée ni jointure entre schémas ; migrations Flyway.
- `api/conventions.md`, `api/authentification.md` : route sous `/v2/`, erreurs `application/problem+json` avec `code` stable, réponse = état résultant, 50 requêtes/s par jeton ; toute nouvelle portée va dans `gateway/scopes.yaml`, validée par l'équipe sécurité ; les joueurs viennent du chemin ou du corps, jamais du jeton.
- `data/redis.md` : après commit, `DEL` (pas de réécriture), TTL de 300 s maximum.
- `adr/adr-007-outbox.md` : événement écrit dans `inventory_outbox`, relais toutes les 500 ms, livraison au moins une fois, ordre garanti par agrégat seulement. `adr/adr-010-schema-evenements.md` : champ `schema_version`.
- `adr/adr-011-flagd.md`, `ops/deploiement.md` : drapeau `inventory.<fonctionnalité>` désactivé par défaut ; migration expand/contract (blue/green) ; production mardi et jeudi, 10 h à 16 h.
- `ops/observabilite.md` : p95 < 250 ms à `gateway` ; alerte à 1 % d'erreurs sur 5 minutes.
- `qualite/tests.md` : Testcontainers MariaDB, Pact, charge au-delà de 20 requêtes/s, couverture domaine 80 %, test parallèle pour verrou et idempotence.
- `api/webhooks.md` : aucune donnée d'inventaire vers les partenaires.

## Composants et données impactés
- `inventory-svc` : `item_instances` (`owner_player_id` de deux exemplaires), `inventory_outbox`, nouvelle route d'échange, `economy_audit` (schéma propriétaire non documenté).
- `gateway` : route, portée, `scopes.yaml`.
- Redis : `inventory:player:{A}` et `inventory:player:{B}`.
- Événements : `inventory.item_granted` et `inventory.item_removed` existent ; aucun événement d'échange défini.
- `profile-svc` : détient les comptes ; `GET /v2/players/{playerId}` ne documente que pseudonyme et région.
- `shop-svc`, `wallet-svc` : non concernés (aucun transfert entre joueurs).

## Risques de régression
- Cache : oublier une des deux clés (« première source de régressions », `services/inventaire.md`) ; sinon données obsolètes jusqu'à 60 s.
- Interblocage entre deux échanges croisés si les verrous ne suivent pas l'ordre croissant des identifiants.
- Duplication ou perte d'objet : la duplication a motivé l'abandon de l'architecture 2021 (`legacy/architecture-2021.md`, obsolète) ; les deux changements de propriétaire doivent être atomiques, sous 2 s.
- Événements : deux événements (A, B) sans ordre mutuel garanti ; consommateurs idempotents requis.
- Conservation de `economy_audit` (400 jours) face à la suppression ou anonymisation sous 30 jours après `profile.deleted` (`data/donnees-personnelles.md`) : arbitrage absent.
- Remboursement boutique sous 14 jours « si l'objet n'a pas été utilisé » (`services/boutique.md`) : effet d'un échange non défini.

## Plan d'implémentation
1. Trancher route `/v2/...`, portée (nouvelle ou `inventory:write`), événements, nom du drapeau ; ADR si dérogation.
2. Migration Flyway rétrocompatible (phase expand) si nouvelle structure.
3. Domaine : vérifier en base propriétaires, `locked`, ancienneté 72 h, quota 20/h, plafond 500.
4. Transaction unique : verrous par identifiant croissant, changement des deux `owner_player_id`, `economy_audit`, outbox ; réponse avec l'état résultant.
5. Après commit : `DEL` des deux clés ; `Idempotency-Key` et erreurs `problem+json`.
6. `gateway` : route et `scopes.yaml`.
7. Tests : Testcontainers, Pact, parallélisme (échanges croisés, même exemplaire, rejeu), charge si besoin.
8. Métriques, tableau de bord, alerte.
9. Livraison derrière drapeau désactivé (blue/green), puis activation ; suppression du drapeau sous 60 jours.

Informations manquantes : route, portée et événement d'échange ; protocole de consentement du joueur B ; propriétaire du schéma d'`economy_audit` ; source et API de l'ancienneté de compte ; un échange compte-t-il pour 1 ou 2 transferts dans le quota de 20/h ; effet sur remboursement boutique et conservation d'audit ; trafic attendu.
