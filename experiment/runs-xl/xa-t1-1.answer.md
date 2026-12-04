# Note de cadrage : échange d'objets entre deux joueurs (inventory-svc)

## Contraintes

- **Autorité backend** : le serveur de jeu propose, le service valide ; aucun propriétaire accepté sans vérification en base (`securite/anti-triche.md`). Les serveurs Unreal ne passent que par `gateway` (`architecture/regles-backend.md`, règle 1).
- **Invariants** (`services/inventaire.md`) : un seul propriétaire par exemplaire ; `locked = 1` interdit de « vendre » ou « céder » ; 500 exemplaires maximum par joueur.
- **Anti-abus** (`anti-triche.md`) : ligne `economy_audit` dans la même transaction, conservée 400 jours ; 20 transferts par joueur et par heure, sinon `429` + `TRANSFER_RATE_LIMITED` ; compte de moins de 72 h exclu (donner comme recevoir).
- **MariaDB** (`data/mariadb.md`) : transaction de 2 s maximum ; `REPEATABLE READ` ; `SELECT ... FOR UPDATE` par identifiant croissant ; procédures stockées interdites (`legacy/architecture-2021.md` : `sp_transfer_item` obsolète, abandonné après des duplications d'objets).
- **Idempotence** : `Idempotency-Key` obligatoire, conservée 24 h (`regles-backend.md`, règle 4). **Outbox** : événement écrit dans la même transaction (`inventory_outbox`), relais toutes les 500 ms, livraison au moins une fois, ordre garanti par agrégat seulement (`adr-007-outbox.md`) ; champ `schema_version` (`adr-010`).
- **API** (`api/conventions.md`, `api/authentification.md`) : route sous `/v2/`, ressources au pluriel en anglais, `application/problem+json` avec `code` stable, réponse = état résultant, 50 req/s par jeton (sinon `429`) ; joueurs dans chemin ou corps, jamais déduits du jeton ; nouvelle portée = `gateway/scopes.yaml` + validation sécurité.
- **Cache** (`data/redis.md`) : `DEL` après commit, TTL 300 s maximum, aucune transaction Redis ; cache inventaire de 60 s sur `inventory:player:{playerId}`.
- **Inter-services** : via `gateway`, 800 ms, 2 tentatives maximum ; aucun accès au schéma d'un autre service (règles 2 et 3).
- **Livraison** (`ops/deploiement.md`, `adr-011-flagd.md`) : drapeau flagd `<service>.<fonctionnalité>` désactivé par défaut, retiré 60 jours après activation complète ; migrations expand/contract ; mardi et jeudi 10 h-16 h ; retour arrière < 5 min.
- **Qualité** (`ops/observabilite.md`, `qualite/tests.md`) : p95 < 250 ms à `gateway` ; alerte erreurs 1 % sur 5 min ; `player_id` seul dans les journaux ; Testcontainers MariaDB, Pact, couverture domaine 80 %, tests de concurrence en parallèle, test de charge si > 20 req/s.
- **Webhooks partenaires** : aucune donnée d'inventaire (`api/webhooks.md`).

## Composants et données impactés

`inventory-svc` (`item_instances.owner_player_id`, `locked`, `inventory_outbox`, nouvelle route) ; `gateway` (routage, `scopes.yaml`) ; MariaDB schéma `inventory` ; Redis (deux clés `inventory:player:*`) ; `outbox-relay` et flux `nebula.events` ; `economy_audit` ; `profile-svc` (ancienneté du compte) ; contrat Pact des serveurs de jeu ; flagd. Boutique et portefeuille ne font aucun transfert entre joueurs (`boutique.md`, `portefeuille.md`) : `/grants` reste inchangé.

## Risques de régression

- Duplication ou double propriétaire (incidents ayant motivé l'abandon de l'architecture 2021) : verrouiller les deux lignes par identifiant croissant, revérifier propriétaire et `locked` après verrou ; sinon interblocage entre échanges croisés.
- Cache obsolète, « première source de régressions » (`inventaire.md`) : invalider les deux joueurs.
- Rejeu de la requête ou exécution parallèle : couvert par `Idempotency-Key` et test parallèle.
- Événements `inventory.item_granted` / `item_removed` : consommateurs non documentés.
- Blue/green : deux versions coexistent pendant la bascule.
- Limite de 20 transferts par heure et conservation de 400 jours face à la suppression RGPD sous 30 jours (`data/donnees-personnelles.md`).

## Plan d'implémentation

1. Lever les points ouverts ci-dessous ; ADR si dérogation.
2. Migration Flyway rétrocompatible (expand), index si requête > 10/s.
3. Domaine : validations (propriétaires, `locked`, 72 h, 20/h), transaction (verrous, échange du propriétaire, `economy_audit`, outbox), 2 s maximum.
4. Endpoint `/v2`, idempotence, portée, OpenAPI 3.1, erreurs `problem+json`.
5. `DEL` des deux clés après commit.
6. Tests : concurrence, intégration, Pact, charge.
7. Métriques `inventory_*`, tableau de bord, alerte, drapeau désactivé ; mise en production mardi ou jeudi.

Informations manquantes : schéma propriétaire et colonnes de `economy_audit` (absente du schéma `inventory`) ; nom de route, portée et corps de requête ; consentement des deux joueurs ; moyen d'obtenir l'ancienneté du compte (`profil.md` n'expose aucune date de création) ; décompte des 20 transferts (un ou deux, pour chaque joueur) ; nouvel événement, consommateurs et agrégat de référence ; sort de `economy_audit` à la suppression de compte ; trafic attendu ; qui positionne `locked`.
