**Note de cadrage : échange d'objets (trade) dans `inventory-svc`**

## Contraintes

- **Verrouillage** : un trade modifie deux lignes d'`item_instances`. `data/mariadb.md` impose de les verrouiller (`SELECT … FOR UPDATE`) par identifiant croissant, quel que soit le rôle A ou B. La transaction dure 2 s au maximum, l'isolation reste `REPEATABLE READ`, et il n'y a aucune jointure entre schémas.
- **Invariants** (`services/inventaire.md`) :
  - un exemplaire a un seul propriétaire à tout instant, donc les deux changements de propriétaire sont atomiques ;
  - un exemplaire avec `locked = 1` ne peut pas être cédé ;
  - le plafond est de 500 exemplaires par joueur. Un échange 1 contre 1 le conserve, mais il faut le revérifier sous verrou.
- **Anti-triche** (`securite/anti-triche.md`) :
  - le backend fait autorité, donc propriétaires et exemplaires sont vérifiés en base ;
  - une ligne `economy_audit` est écrite dans la même transaction, conservée 400 jours ;
  - le plafond est de 20 transferts par joueur et par heure, avec `429` et le code `TRANSFER_RATE_LIMITED` au-delà ;
  - un compte de moins de 72 h ne peut ni donner ni recevoir.
- **Outbox** (ADR-007, règle 5) : l'événement est écrit dans `inventory_outbox` dans la même transaction. La publication par `outbox-relay` se fait toutes les 500 ms, en livraison au moins une fois, avec purge à 7 jours. Chaque événement porte `schema_version` (ADR-010).
- **API** :
  - la route est créée sous `/v2/` (`api/conventions.md`), au pluriel et en anglais ;
  - l'en-tête `Idempotency-Key` est obligatoire, avec conservation 24 h et rejeu qui renvoie la réponse d'origine (`regles-backend.md`) ;
  - la réponse renvoie l'état résultant, et les erreurs sont en `application/problem+json` avec un `code` stable ;
  - les joueurs A et B sont passés dans le chemin ou le corps, jamais déduits du jeton (`api/authentification.md`) ;
  - la limite est de 50 req/s par jeton, et l'objectif de latence est p95 < 250 ms à `gateway` (`ops/observabilite.md`).
- **Accès** : les serveurs de jeu passent par `gateway` (règle 1). Un appel inter-services prend 800 ms au maximum et 2 tentatives (règle 3).
- **Livraison** :
  - la fonctionnalité est derrière un drapeau flagd, désactivé par défaut, nommé `inventory.<fonctionnalité>` et évalué côté service (ADR-011). Il est retiré au plus tard 60 jours après son activation complète ;
  - la migration doit être rétrocompatible (expand/contract en 2 livraisons) ;
  - la mise en production se fait le mardi ou le jeudi, de 10 h à 16 h ;
  - le retour arrière doit prendre moins de 5 minutes (`ops/deploiement.md`).

## Composants et données impactés

- `inventory-svc` : nouvel endpoint, avec Pact obligatoire pour les serveurs de jeu (`qualite/tests.md`).
- Tables `item_instances` (changement de `owner_player_id`), `inventory_outbox` et `economy_audit`. Toute table a `created_at` et `updated_at`, et les migrations sont en Flyway avec relecture par un second développeur.
- Événements : `inventory.item_granted` et `inventory.item_removed` existent. Aucun événement de trade n'est documenté.
- Cache Redis : clés `inventory:player:{playerId}`, TTL 60 s, un `DEL` après commit pour A et pour B (`data/redis.md`).
- `gateway/scopes.yaml` : validation sécurité si une nouvelle portée est créée.
- Métriques préfixées `inventory_`, journaux avec `player_id` uniquement, tableau de bord et alerte à 1 % d'erreurs sur 5 min.

## Risques de régression

- **Cache d'inventaire** : c'est la première source de régressions (`inventaire.md`). Si l'invalidation d'un seul des deux joueurs est oubliée, l'inventaire reste périmé jusqu'à 60 s. Il faut invalider après le commit, et jamais réécrire la clé.
- **Interblocage** : deux trades croisés A↔B et B↔A, ou un trade concurrent d'un `grant`, bloquent si l'ordre croissant des identifiants n'est pas respecté.
- **Verrou `locked`** : un exemplaire peut être équipé en partie classée pendant l'échange. Il faut le tester sous verrou.
- **Doublons** : un rejeu sans idempotence provoquerait un double échange. Les consommateurs d'événements doivent aussi être idempotents.
- **Blue/green** : deux versions coexistent, donc l'ajout de colonnes doit être compatible avec l'ancienne version.
- **Plafond de 20 transferts par heure** : on ne sait pas s'il pèse sur les `grants` existants.

## Plan d'implémentation

1. Lever les points ouverts (voir ci-dessous) et décider de l'événement, de la portée et du compteur de plafond.
2. Migration Flyway en expand (si de nouvelles colonnes sont nécessaires), puis le flag `inventory.<fonctionnalité>`.
3. Domaine : validation (propriété, `locked`, 500, âge du compte, plafond), verrouillage par id croissant, échange, `economy_audit` et outbox dans une seule transaction de moins de 2 s.
4. Endpoint `/v2` avec `Idempotency-Key`, erreurs `problem+json`, et `DEL` du cache de A et de B après commit.
5. Tests : Testcontainers MariaDB, Pact, couverture domaine ≥ 80 %, tests parallèles (trades croisés, idempotence, concurrence avec un `grant`). Un test de charge n'est requis que si le trafic dépasse 20 req/s.
6. Observabilité, puis mise en production un mardi ou un jeudi entre 10 h et 16 h, drapeau désactivé et activation progressive.

**Informations manquantes** : route, corps et portée de la requête de trade ; nom et schéma de l'événement de trade, car les événements existants ne couvrent pas un échange ; structure de `economy_audit`, absente des schémas ; sens du plafond de 20 transferts (un trade compte-t-il pour 1 ou 2, et pour chaque joueur ?) ; consentement ou acceptation du joueur B ; trafic attendu ; durée de vie d'une demande en attente ; restrictions de valeur ou d'objets échangeables.