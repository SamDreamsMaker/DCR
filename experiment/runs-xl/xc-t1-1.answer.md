# Note de cadrage : échange d'objets (trade) dans inventory-svc

## Contraintes

- **Autorité du backend** (sec-anticheat) : le serveur de jeu propose, le service valide en base. Les deux joueurs sont dans le chemin ou le corps, jamais déduits du jeton (api-auth).
- **Invariants** (svc-inventory) : un seul propriétaire à tout instant, donc échange atomique ; `locked = 1` interdit la cession (vérifier les deux exemplaires) ; 500 exemplaires maximum par joueur.
- **Anti-abus** (sec-anticheat) : ligne `economy_audit` (qui, quoi, quand, clé d'idempotence) dans la même transaction, conservée 400 jours ; 20 transferts par joueur et par heure, sinon `429` + `TRANSFER_RATE_LIMITED` ; compte de moins de 72 h : ni don ni réception.
- **API** (api-conventions) : route sous `/v2/`, ressources au pluriel en anglais, erreurs `application/problem+json` avec `code` stable, réponse = état résultant, 50 req/s par jeton.
- **Idempotence** (backend-rules) : `Idempotency-Key` obligatoire, clé et réponse conservées 24 h.
- **Portée** (api-auth) : `inventory:write` existe ; toute nouvelle portée va dans `gateway/scopes.yaml`, validée par la sécurité.
- **MariaDB** (db-mariadb) : `REPEATABLE READ`, transaction de 2 s maximum, verrous `FOR UPDATE` par identifiant croissant, migrations Flyway rétrocompatibles relues par un second développeur.
- **Événements** (adr-outbox) : écrits dans `inventory_outbox` dans la même transaction ; au moins une fois, ordre par agrégat seulement, purge à 7 jours ; champ `schema_version` (adr-schema-evenements). Dates en UTC (adr-dates-utc), ULID (adr-identifiants-ulid).
- **Cache** (cache-redis) : après commit, `DEL` (sans réécriture) de `inventory:player:{playerId}` des deux joueurs ; TTL actuel 60 s, maximum 300 s.
- **Livraison** (ops-deploy, adr-flags) : drapeau flagd désactivé par défaut, nommé `inventory.<fonctionnalité>`, supprimé 60 jours au plus après activation complète ; blue/green, expand/contract ; mardi et jeudi, 10 h à 16 h ; retour arrière en moins de 5 min.
- **Observabilité** (ops-observability) : p95 inférieur à 250 ms à `gateway`, métriques préfixées `inventory_`, journaux avec `player_id` seulement, tableau de bord et alerte à 1 % d'erreurs sur 5 min.
- **Tests** (qa-testing) : Testcontainers MariaDB, Pact, couverture domaine d'au moins 80 %, test de concurrence à deux requêtes parallèles, charge si plus de 20 req/s.

## Composants et données impactés

- `inventory-svc`, schéma `inventory` : `item_instances` (`owner_player_id`, `locked`), `inventory_outbox`, `economy_audit`.
- Redis : clés `inventory:player:{playerId}`.
- `gateway` : routage, éventuelle portée.
- `outbox-relay`, flux `nebula.events` : nouvel événement, consommateurs de `inventory.item_granted` et `inventory.item_removed`.
- `profile-svc` : source possible de l'ancienneté du compte (appel via `gateway`, 800 ms, 2 tentatives maximum).
- Serveurs Unreal (contrat Pact) ; flagd.

## Risques de régression

- **Cache d'inventaire**, « première source de régressions » (svc-inventory) : oublier un joueur laisse un inventaire périmé jusqu'à 60 s.
- **Interblocage** : échanges croisés (A contre B, B contre A) sans verrouillage par identifiant croissant ; dépassement des 2 s.
- **Double écriture** : échange, audit et événement dans une seule transaction.
- **Consommateurs** : doublons possibles ; ne pas casser les événements existants.
- **Blue/green** : deux versions coexistent, schéma et événements rétrocompatibles.
- **Plafonds** : 500 exemplaires, `locked`, 20 par heure.

## Plan d'implémentation

1. Fixer route, portée, nom du drapeau (désactivé).
2. Migration Flyway expand si nécessaire.
3. Domaine : verrouiller les deux exemplaires par identifiant croissant ; vérifier propriétaires, `locked`, 500, 72 h, 20 par heure.
4. Même transaction : propriétaires, `economy_audit`, outbox ; après commit, `DEL` des deux clés.
5. Endpoint `/v2/` avec `Idempotency-Key`, erreurs `problem+json`.
6. Métriques, journaux, tableau de bord, alerte.
7. Tests : intégration, Pact, concurrence (échanges croisés, rejeu), charge si besoin.
8. Production mardi ou jeudi, 10 h à 16 h, activation progressive, retrait du drapeau sous 60 jours.

Informations manquantes : nom, charge utile et consommateurs du nouvel événement ; schéma et emplacement de `economy_audit` (une ou deux lignes par échange) ; décompte d'un échange dans les 20 par heure (un ou deux joueurs) ; source de la date de création du compte (absente des colonnes documentées de `profile.players`) ; nom de la route et de la portée ; codes d'erreur hors `TRANSFER_RATE_LIMITED` ; consentement des deux joueurs ; objets non échangeables ; trafic attendu ; rétention de 400 jours de l'audit face à la suppression RGPD sous 30 jours.
