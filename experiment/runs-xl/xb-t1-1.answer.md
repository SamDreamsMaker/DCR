# Note de cadrage : échange d'objets entre deux joueurs (inventory-svc)

## Contraintes

- **Invariants** (services/inventaire.md) : un seul propriétaire par exemplaire à tout instant ; `locked = 1` interdit la cession (les deux exemplaires doivent avoir `locked = 0`) ; maximum 500 exemplaires par joueur.
- **Autorité et audit** (securite/anti-triche.md) : tout est vérifié en base ; ligne `economy_audit` (qui, quoi, quand, clé d'idempotence) dans la même transaction, conservée 400 jours ; plafond de 20 transferts par joueur et par heure, au-delà `429` + `TRANSFER_RATE_LIMITED` ; un compte de moins de 72 heures ne peut ni donner ni recevoir.
- **Architecture** (architecture/regles-backend.md) : serveurs de jeu uniquement via `gateway` ; un service, un schéma ; appels inter-services via `gateway`, 800 ms maximum, 2 tentatives ; `Idempotency-Key` obligatoire, conservée 24 h ; état et événement dans la même transaction.
- **MariaDB** (data/mariadb.md) : REPEATABLE READ, transaction de 2 s maximum, `SELECT ... FOR UPDATE` par identifiant croissant, aucune jointure ni clé étrangère entre schémas, requête de plus de 10/s indexée.
- **Événements** (adr-007-outbox.md) : `inventory_outbox`, relais toutes les 500 ms, livraison au moins une fois, ordre garanti par agrégat seulement, purge à 7 jours.
- **Cache** (data/redis.md, services/inventaire.md) : clé `inventory:player:{playerId}`, TTL 60 s ; après commit, `DEL` de la clé de chaque joueur touché (A et B).
- **API** (api/conventions.md, api/authentification.md) : route neuve sous `/v2/`, erreurs `application/problem+json` à `code` stable, réponse = état résultant, 50 requêtes/s par jeton ; joueur dans le chemin ou le corps, jamais déduit du jeton ; nouvelle portée dans `gateway/scopes.yaml`, validée par l'équipe sécurité.
- **Exploitation** (ops/deploiement.md, adr-011-flagd.md, ops/observabilite.md) : drapeau `flagd` désactivé par défaut, nommé `<service>.<fonctionnalité>`, supprimé 60 jours au plus après activation ; migration expand/contract en deux livraisons ; production mardi et jeudi, 10 h-16 h ; retour arrière en moins de 5 minutes ; p95 < 250 ms à `gateway` ; alerte d'erreurs à 1 % sur 5 minutes ; journaux avec `player_id` uniquement.
- **Tests** (qualite/tests.md) : Testcontainers MariaDB, Pact, charge au-delà de 20 requêtes/s, couverture domaine 80 %, concurrence testée par deux requêtes parallèles.

## Composants et données impactés

- `gateway` : route, portée, limite de débit.
- `inventory-svc` : `item_instances` (`owner_player_id`), `inventory_outbox`, `economy_audit`.
- Redis : deux clés `inventory:player:*` par échange.
- `profile-svc` : ancienneté du compte (72 h) ; `GET /v2/players/{playerId}` n'expose que pseudonyme et région (services/profil.md).
- `outbox-relay`, flux `nebula.events`, consommateurs, export analytique.
- Serveurs Unreal (contrat Pact), `flagd`.

## Risques de régression

- Cache : oubli de `DEL` pour un des deux joueurs, « première source de régressions » (services/inventaire.md).
- Interblocage sur échanges croisés A↔B si l'ordre croissant des identifiants n'est pas respecté.
- Transaction de plus de 2 s si l'appel à `profile-svc` (jusqu'à 2 × 800 ms) est fait dedans (déduction).
- Rejeu sans `Idempotency-Key` : double échange.
- Consommateurs d'`inventory.item_granted`/`inventory.item_removed` perturbés si l'échange les réutilise (hypothèse).
- Blue/green : migration rétrocompatible obligatoire.
- Plafond 20/h : Redis n'étant jamais source de vérité (architecture/regles-backend.md), compter via `economy_audit` indexé (déduction).
- Audit de 400 jours possiblement en conflit avec la suppression sous 30 jours (data/donnees-personnelles.md).

## Plan d'implémentation

1. Trancher les informations manquantes ci-dessous.
2. Livraison 1 : migration Flyway (`economy_audit` si absente, index du plafond horaire), relue par un second développeur ; drapeau `inventory.trade` (nom proposé) désactivé.
3. Endpoint `/v2/` avec `Idempotency-Key` ; contrôles hors transaction (72 h, plafond 20/h).
4. Transaction : verrou des deux exemplaires par identifiant croissant, contrôle propriétaire et `locked = 0`, changement de propriétaire, audit, outbox ; commit sous 2 s.
5. `DEL` des clés de A et B ; métriques `inventory_*`, tableau de bord, alerte 1 %.
6. Tests : Testcontainers, Pact, concurrence, charge si > 20 req/s.
7. Production mardi ou jeudi, 10 h-16 h ; retrait du drapeau sous 60 jours.

Informations manquantes : route et portée exactes ; événement(s) d'échange et schéma (seuls `inventory.item_granted` et `inventory.item_removed` sont documentés) ; propriétaire de `economy_audit` (absente de la fiche inventaire) ; source de la date de création du compte ; trafic attendu ; consentement des deux joueurs, expiration, annulation ; joueur(s) comptés pour le plafond 20/h ; remboursement boutique (14 jours) d'un objet échangé ; réconciliation audit 400 jours / RGPD 30 jours.
