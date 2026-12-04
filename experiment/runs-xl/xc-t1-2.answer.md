# Note de cadrage : échange d'objets (trade) dans inventory-svc

## Contraintes

**Anti-triche et invariants**
- Le backend fait autorité : le serveur de jeu propose, le service valide, aucun propriétaire accepté sans vérification en base (sec-anticheat).
- Un exemplaire a un seul propriétaire à tout instant ; `locked = 1` interdit de le céder ; maximum 500 exemplaires par joueur (svc-inventory). Un échange 1 contre 1 laisse les deux totaux inchangés (déduction, non documentée).
- Audit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), même transaction, conservé 400 jours ; plafond de 20 transferts par joueur et par heure, sinon `429` `TRANSFER_RATE_LIMITED` ; compte de moins de 72 h : ni donner ni recevoir (sec-anticheat).

**API et architecture**
- Route neuve sous `/v2/`, ressources au pluriel en anglais, erreurs `application/problem+json` avec `code` stable, réponse = état résultant, identifiants opaques ; 50 requêtes/s par jeton, sinon `429` (api-conventions).
- Joueurs dans le chemin ou le corps, jamais déduits du jeton ; nouvelle portée dans `gateway/scopes.yaml`, validée par l'équipe sécurité (api-auth).
- `Idempotency-Key` obligatoire, conservée 24 h ; événement écrit dans la même transaction (backend-rules 4 et 5, ADR-007) ; événement avec `schema_version` (ADR-010) ; identifiants créés en ULID (ADR-005).
- Un service, un schéma : pas de lecture du schéma `profile` ; appels inter-services via `gateway`, 800 ms maximum, 2 tentatives (backend-rules 2 et 3).

**Données**
- MariaDB 10.11, `REPEATABLE READ`, transaction de 2 s maximum, verrous `FOR UPDATE` par identifiant croissant (db-mariadb). Migration Flyway rétrocompatible, relue par un second développeur.
- Redis : `DEL` après commit de `inventory:player:{playerId}` de chaque joueur touché (cache-redis, svc-inventory).

**Livraison**
- Drapeau `flagd` désactivé par défaut, nommé `inventory.<fonctionnalité>`, retiré 60 jours au plus après activation complète (ops-deploy, ADR-011). Migrations expand/contract en deux livraisons ; mise en production mardi et jeudi, 10 h à 16 h.
- p95 inférieur à 250 ms à `gateway` ; métriques préfixées `inventory_` ; `player_id` jamais le pseudonyme dans les journaux ; tableau de bord et alerte à 1 % d'erreurs sur 5 minutes (ops-observability).
- Testcontainers MariaDB, Pact, test de charge au-delà de 20 requêtes/s, couverture domaine 80 %, tests parallèles pour verrou et idempotence (qa-testing).

## Composants et données impactés
- inventory-svc : `item_instances` (`owner_player_id` de deux lignes), `inventory_outbox`, nouvelle route ; `economy_audit` (emplacement non documenté).
- `gateway` : route, portée, limiteur ; clés Redis des deux joueurs.
- `outbox-relay` vers `nebula.events` : relève toutes les 500 ms, livraison au moins une fois, ordre par agrégat, purge à 7 jours (ADR-007).
- profile-svc : seule source possible de l'âge du compte, via API ; `players` n'expose que `id`, `display_name`, `region`, `deleted_at`.

## Risques de régression
- Cache, « première source de régressions » : oublier un joueur laisse un inventaire périmé 60 s.
- Interblocage entre échanges croisés sans ordre croissant ; transaction de plus de 2 s tuée.
- Événement hors transaction (perte) ; consommateurs non idempotents (doublons).
- Rejeu sans clé : double échange.
- Réutiliser `inventory.item_granted` et `inventory.item_removed` : les consommateurs actuels verraient des attributions et retraits d'échange (documentation silencieuse).
- `economy_audit` conservé 400 jours contre suppression ou anonymisation sous 30 jours après `profile.deleted` (data-privacy) : conflit non tranché.

## Plan d'implémentation
1. Trancher les points manquants ; ADR si dérogation.
2. Livraison 1 : migration Flyway (ajout seulement) ; portée dans `scopes.yaml`.
3. Domaine : valider propriété, `locked`, âge du compte, plafond ; verrouiller par identifiant croissant ; échanger les propriétaires ; écrire audit et outbox dans une transaction.
4. Endpoint `/v2/` avec `Idempotency-Key` ; `DEL` des deux clés après commit.
5. Métriques, tableau de bord, alerte ; drapeau `inventory.trade` (nom proposé) éteint.
6. Tests : intégration, Pact, concurrence (échanges croisés, rejeu), charge.
7. Mise en production mardi ou jeudi ; retrait du drapeau ensuite.

Informations manquantes : forme de la route et du corps ; portée à utiliser ; événement de trade (nom, charge) ; schéma et propriétaire de `economy_audit` (absente du schéma `inventory`) ; nombre de lignes d'audit par échange et décompte des 20 transferts par heure ; source de la date de création du compte ; protocole d'acceptation des deux joueurs et expiration ; trafic attendu ; sort d'`economy_audit` à la suppression de compte.
