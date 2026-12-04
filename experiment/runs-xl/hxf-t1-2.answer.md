**Note de cadrage : trade d'objets entre deux joueurs (inventory-svc)**

## Contraintes
- **Invariants inventaire** (svc-inventory) :
  - Un exemplaire a exactement un propriétaire à tout instant.
  - Un exemplaire avec `locked = 1` ne peut être ni vendu ni cédé. Les deux exemplaires doivent donc être `locked = 0`.
  - Un joueur possède au plus 500 exemplaires. Comme l'échange est 1 contre 1, le total de chaque joueur ne change pas. Ce point reste à vérifier si l'échange peut devenir asymétrique.
- **Anti-triche** (sec-anticheat) :
  - Le backend fait autorité. Aucun propriétaire n'est accepté sans vérification en base.
  - Chaque transfert est inscrit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction. Cette table est conservée 400 jours.
  - Plafond de 20 transferts par joueur et par heure. Au-delà : `429` avec le code `TRANSFER_RATE_LIMITED`.
  - Un compte créé depuis moins de 72 h ne peut ni donner ni recevoir d'objet.
- **API** (api-conventions) :
  - La route est créée sous `/v2/`, avec des noms de ressources au pluriel et en anglais.
  - Erreurs en `application/problem+json` avec un champ `code` stable.
  - L'endpoint renvoie l'état résultant.
  - Les identifiants exposés sont opaques.
  - Limite de 50 req/s par jeton de serveur de jeu.
- **Backend-rules** :
  - Les serveurs de jeu passent par `gateway`.
  - L'en-tête `Idempotency-Key` est obligatoire. Clé et réponse sont conservées 24 h, et un rejeu renvoie la réponse d'origine.
  - Les appels inter-services sont limités à 800 ms et 2 tentatives.
  - L'état et l'événement sont écrits dans la même transaction (ADR-007).
- **MariaDB** (db-mariadb) :
  - Transaction de 2 s maximum.
  - Isolation `REPEATABLE READ`.
  - Verrous `FOR UPDATE` pris par identifiant croissant : il faut trier les deux `item_instances.id` avant de les verrouiller.
  - Pas de procédure stockée.
  - Migration Flyway relue par un second développeur.
- **Outbox** (adr-outbox) :
  - L'événement est écrit dans `inventory_outbox`. `outbox-relay` le lit toutes les 500 ms.
  - Livraison au moins une fois : les consommateurs doivent être idempotents.
  - Purge après 7 jours.
- **Redis** (cache-redis, svc-inventory) :
  - Après commit, faire `DEL` de `inventory:player:{playerId}` pour chacun des deux joueurs. Ne pas réécrire la clé. TTL maximal 300 s.
- **Déploiement** (ops-deploy) :
  - Blue/green : migration rétrocompatible en expand/contract, sur deux livraisons.
  - Fonctionnalité derrière un drapeau `flagd`, désactivé par défaut.
  - Mise en production le mardi ou le jeudi, de 10 h à 16 h.
  - Retour arrière en moins de 5 min.
- **Observabilité** (ops-observability) :
  - Objectif p95 < 250 ms à `gateway`.
  - Métriques préfixées `inventory_`.
  - Logs JSON avec `player_id` uniquement, et `x-trace-id` propagé.
  - Tableau de bord et alerte sur le taux d'erreurs (1 % sur 5 min).

## Composants et données impactés
- `inventory-svc` : nouvelle route `POST /v2/...` pour le trade, qui nécessite une portée d'authentification (voir les informations manquantes).
- Tables `item_instances` (changement de `owner_player_id` sur deux lignes) et `inventory_outbox`.
- `economy_audit` : l'adoption de cette table dans le schéma `inventory` est à confirmer. La règle « un service, un schéma » interdit d'écrire dans le schéma d'un autre service.
- Événements : `inventory.item_granted` et `inventory.item_removed` existent. Aucun événement de trade n'est documenté.
- Clés Redis `inventory:player:{A}` et `inventory:player:{B}`.
- `gateway` (point d'entrée), `flagd`, `outbox-relay`.
- Consommateurs de `nebula.events` (non listés).
- Contrat Pact avec les serveurs de jeu.

## Risques de régression
- **Cache** : c'est la première source de régressions (svc-inventory). Si on oublie `DEL` sur l'un des deux joueurs, l'inventaire reste périmé jusqu'à 60 s.
- **Interblocage** si les verrous ne suivent pas l'ordre des identifiants croissants.
- **Transaction trop longue** (> 2 s) : elle est tuée par le superviseur.
- **Double échange** sur rejeu ou requêtes parallèles : l'idempotence et le verrouillage doivent être testés.
- **Contournement des plafonds** : 20 transferts par heure et règle des 72 h. Il faut préciser comment ces plafonds s'appliquent aux deux parties.
- **Exemplaire verrouillé** : un échange d'un exemplaire équipé en partie classée serait invalide.
- **Consommateurs d'événements** : doublons possibles (livraison au moins une fois) et ordre garanti seulement par agrégat.
- **Migration** incompatible avec le blue/green.

## Plan d'implémentation
1. Cadrer le contrat : route `/v2/`, corps, codes d'erreur stables, événement(s) de trade.
2. Migration Flyway en expand : au besoin, table d'audit, index et colonnes (avec `created_at` et `updated_at`).
3. Transaction unique, dans cet ordre :
   - verrouiller les deux exemplaires par id croissant ;
   - contrôler les propriétaires, `locked`, l'âge des comptes (72 h) et le plafond de 20 transferts par heure ;
   - échanger les propriétaires ;
   - écrire `economy_audit` ;
   - écrire `inventory_outbox`.
4. Après commit, faire `DEL` des deux clés de cache.
5. Idempotence via `Idempotency-Key` (24 h).
6. Métriques, tableau de bord et alerte.
7. Tests :
   - Testcontainers MariaDB ;
   - Pact ;
   - tests parallèles (même clé, et échanges croisés pour les interblocages) ;
   - test de charge si le trafic dépasse 20 req/s ;
   - couverture du domaine ≥ 80 %.
8. Livrer derrière un drapeau `flagd` désactivé, un mardi ou un jeudi entre 10 h et 16 h.

Informations manquantes : portée d'authentification pour le trade (seule `inventory:write` est documentée pour les attributions, et `api-auth` n'a pas été consulté) ; propriété du schéma de `economy_audit` ; noms et schémas des événements de trade ; trafic attendu ; consommateurs de `nebula.events` ; règles de consentement ou d'acceptation par les joueurs ; décompte du plafond de 20 par joueur (côté demandeur, ou aussi côté receveur) ; équivalence de valeur des objets, et trades interdits ou non pour certains objets du catalogue.