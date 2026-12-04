**Note de cadrage : échange d'objets (trade) dans `inventory-svc`**

## Contraintes

- **Autorité backend** (`securite/anti-triche.md`) : le serveur de jeu propose, le service valide. Aucun propriétaire n'est accepté sans vérification en base.
- **Invariants inventaire** (`services/inventaire.md`) :
  - un exemplaire a exactement un propriétaire à tout instant ;
  - un exemplaire avec `locked = 1` ne peut être ni vendu ni cédé, donc il est exclu du trade ;
  - plafond de 500 exemplaires par joueur, à vérifier pour A et pour B après l'échange.
- **Anti-triche** : chaque transfert est inscrit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction. Rétention de 400 jours.
  - Plafond de 20 transferts par joueur et par heure, au-delà `429` avec le code `TRANSFER_RATE_LIMITED`.
  - Un compte de moins de 72 h ne peut ni donner ni recevoir.
- **Transaction MariaDB** (`data/mariadb.md`) :
  - durée maximale de 2 s ;
  - `REPEATABLE READ` non modifiable ;
  - verrous `SELECT ... FOR UPDATE` pris par identifiant croissant ;
  - pas de procédures stockées ;
  - migrations Flyway `V<année><mois><jour>_<n>__description.sql`, relues par un second développeur ;
  - `created_at` et `updated_at` sur toute table.
- **Outbox** (`adr-007-outbox.md`, règle 5) : l'événement est écrit dans `inventory_outbox` dans la même transaction. `outbox-relay` lit toutes les 500 ms, la livraison est au moins une fois, donc les consommateurs doivent être idempotents. Purge après 7 jours.
- **API** (`api/conventions.md`, `architecture/regles-backend.md`) :
  - route sous `/v2/`, ressources au pluriel en anglais, identifiants opaques ;
  - erreurs en `application/problem+json` avec un `code` stable ;
  - l'endpoint renvoie l'état résultant ;
  - `Idempotency-Key` obligatoire, clé et réponse conservées 24 h ;
  - limite de 50 req/s par jeton de serveur de jeu.
- **Accès** : le serveur de jeu passe par `gateway` (règles 1 et 3 : 800 ms max, 2 tentatives max). Auth mTLS puis JWT de 15 min (`api/authentification.md`). Les deux joueurs sont fournis dans le corps de la requête, jamais déduits du jeton.
- **Cache** (`data/redis.md`) : invalider par `DEL` la clé `inventory:player:{playerId}` des deux joueurs après le commit. Pas de réécriture, TTL max de 300 s.
- **Flag** (`adr-011-flagd.md`) : un drapeau `inventory.trading` (nom proposé, suivant `<service>.<fonctionnalité>`), évalué côté service et supprimé 60 jours après activation complète.

## Composants et données impactés

- `inventory-svc` : nouvel endpoint de trade.
- Table `item_instances` : changement de `owner_player_id` pour deux lignes.
- Table `inventory_outbox` : nouveaux événements. Seuls `inventory.item_granted` et `inventory.item_removed` existent aujourd'hui.
- Table `economy_audit` : voir « Informations manquantes ».
- `gateway` : route, et portée `inventory:write` ou nouvelle portée. Toute nouvelle portée va dans `gateway/scopes.yaml` avec validation sécurité.
- Redis : clés des deux joueurs.
- `flagd`, tests Pact (endpoint consommé par les serveurs de jeu).
- Webhooks partenaires : aucun impact. La liste des événements exposés est fixée par contrat et ne contient aucune donnée d'inventaire (`api/webhooks.md`).

## Risques de régression

- **Cache d'inventaire** : c'est la première source de régressions selon `inventaire.md`. Il faut invalider les deux joueurs, et seulement après le commit.
- **Interblocage** : deux trades croisés A↔B peuvent se bloquer si les verrous ne suivent pas l'ordre des identifiants croissants.
- **Double soumission ou rejeu** : sans `Idempotency-Key`, l'échange peut être appliqué deux fois.
- **Quota** : le trade consomme-t-il 1 ou 2 transferts du plafond de 20 par heure ? Ce point change le comportement des flux existants (voir ci-dessous).
- **Plafond de 500 exemplaires** : un échange 1-contre-1 laisse le nombre inchangé pour chaque joueur, mais le contrôle reste nécessaire si l'on étend à plusieurs objets.
- **Consommateurs d'événements** : ils réagissent peut-être à `item_granted` et `item_removed`, et pourraient mal interpréter un trade.
- **Exemplaire verrouillé entre-temps** : `locked` doit être relu sous verrou.

## Plan d'implémentation

1. Décider du modèle d'événement et de la portée (ADR si dérogation).
2. Migration Flyway éventuelle, relue par un second développeur.
3. Domaine : validations (propriété, `locked`, compte ≥ 72 h, quota, plafond de 500).
4. Transaction unique : `FOR UPDATE` par id croissant, deux `UPDATE`, ligne `economy_audit`, ligne outbox. Durée sous 2 s.
5. Endpoint `POST /v2/...` avec `Idempotency-Key`, erreurs `problem+json`, `DEL` des clés après commit.
6. Flag `inventory.trading` et déclaration de la portée.
7. Tests : Testcontainers MariaDB, Pact, et test de concurrence avec deux requêtes parallèles (trades croisés et rejeu). Test de charge seulement si plus de 20 req/s attendues.

Informations manquantes : nom et forme de la route ; portée à utiliser (`inventory:write` ou nouvelle) ; événements à émettre pour un trade ; propriétaire et schéma de la table `economy_audit` (la règle « un service, un schéma » s'applique) ; décompte du trade dans le plafond de 20 par heure ; comportement en cas d'échec partiel ; trafic attendu ; consommateurs des événements d'inventaire ; existence éventuelle d'un runbook inventaire (non trouvé).