**Note de cadrage : échange d'objets (trade) dans `inventory-svc`**

## Contraintes

**Invariants inventaire** (svc-inventory)
- Un exemplaire a exactement un propriétaire à tout instant. Le swap A↔B doit donc être atomique.
- Un exemplaire avec `locked = 1` ne peut être ni vendu ni cédé. L'échange doit le refuser.
- Un joueur possède au plus 500 exemplaires. Un échange 1 contre 1 laisse le total inchangé, mais il faut vérifier ce plafond si on autorise plus tard des échanges asymétriques.

**Architecture** (backend-rules)
- Les serveurs de jeu passent uniquement par `gateway`, jamais directement par MariaDB ou Redis.
- Un service, un schéma : les vérifications sur le wallet, les comptes ou d'autres données passent par API ou événements.
- Les appels entre services ont un délai maximal de 800 ms et au plus 2 tentatives.
- `Idempotency-Key` est obligatoire sur tout endpoint qui modifie un état. Clé et réponse sont conservées 24 h.
- Pas de double écriture : l'état et l'événement sont écrits dans la même transaction (ADR-007).

**API** (api-conventions)
- La route doit être créée sous `/v2/`. Les erreurs sont en `application/problem+json` avec un champ `code` stable.
- L'endpoint renvoie l'état résultant de la ressource.
- Limite de 50 requêtes/s par jeton de serveur de jeu, puis `429`.

**Anti-triche** (sec-anticheat)
- Le backend fait autorité : propriétaires et exemplaires sont vérifiés en base.
- Chaque transfert est inscrit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction. Ces lignes sont conservées 400 jours.
- Plafond de 20 transferts par joueur et par heure. Au-delà : `429` avec le code `TRANSFER_RATE_LIMITED`.
- Un compte créé depuis moins de 72 heures ne peut ni donner ni recevoir d'objet.

**Base de données** (db-mariadb)
- MariaDB 10.11, `REPEATABLE READ`, transaction de 2 s maximum.
- Les `SELECT ... FOR UPDATE` sur plusieurs lignes d'une même table se font par identifiant croissant. C'est essentiel ici, car les deux exemplaires sont dans `item_instances`.
- Les migrations sont en Flyway (`V<année><mois><jour>_<n>__description.sql`) et relues par un second développeur. Les procédures stockées sont interdites.

**Cache** (cache-redis, svc-inventory)
- Clé `inventory:player:{playerId}`, mise en cache 60 s (TTL maximal autorisé : 300 s).
- Après le commit, `DEL` sur la clé de chaque joueur touché, donc A et B. Pas de réécriture.

**Livraison** (ops-deploy, ops-observability, qa-testing)
- Blue/green : migration rétrocompatible en expand/contract, sur deux livraisons.
- Fonctionnalité derrière un drapeau `flagd`, désactivé par défaut.
- Fenêtres de mise en production : mardi et jeudi, 10 h–16 h.
- Objectif p95 < 250 ms à `gateway`.
- Métriques préfixées `inventory_`, journaux avec `player_id` uniquement, tableau de bord et alerte d'erreurs à 1 % sur 5 minutes.

## Composants et données impactés

- `inventory-svc` : nouvel endpoint `/v2/...` d'échange. Le chemin exact n'est pas défini dans la documentation.
- Tables `item_instances` (changement de `owner_player_id` sur 2 lignes) et `inventory_outbox`.
- `economy_audit` : le document ne dit pas à quel schéma elle appartient, ni si elle existe déjà.
- Événements : `inventory.item_granted` et `inventory.item_removed` existent. Aucun événement d'échange n'est documenté.
- Redis : deux clés `inventory:player:{id}` à invalider.
- `gateway`, `outbox-relay` (lecture toutes les 500 ms, publication sur `nebula.events`), flux `nebula.events`.
- Consommateurs d'événements : livraison au moins une fois, donc ils doivent être idempotents. L'ordre n'est garanti que pour un même agrégat.
- Tests Pact avec les serveurs de jeu.

## Risques de régression

- **Cache périmé** : c'est la première source de régressions selon svc-inventory. Un oubli d'invalidation de A ou de B affiche un inventaire faux pendant 60 s.
- **Interblocage** : deux échanges croisés (A↔B et B↔A) verrouillent les mêmes lignes dans un ordre différent. Il faut trier les identifiants.
- **Transaction trop longue** : au-delà de 2 s, le superviseur la tue. Les appels externes sont à placer hors de la transaction.
- **Rejeu** : sans idempotence, un échange peut être exécuté deux fois. Il faut un test de requêtes parallèles (qa-testing).
- **Événements** : si les consommateurs existants de `item_granted` et `item_removed` ne sont pas idempotents, ils feront des doublons.
- **Compatibilité blue/green** : une version ancienne et une version nouvelle coexistent pendant la bascule. Il faut donc une migration rétrocompatible.
- **Quotas** : mal compter les 20 transferts par heure bloquerait les échanges légitimes. Il faut aussi décider si un échange compte pour un transfert ou pour deux.

## Plan d'implémentation

1. Lever les informations manquantes (ci-dessous) et décider de l'ADR si une dérogation est nécessaire.
2. Migration Flyway, rétrocompatible : `economy_audit` si elle n'existe pas, et éventuellement l'index nécessaire.
3. Domaine : validation (propriété, `locked`, plafond de 500, ancienneté de compte ≥ 72 h, quota 20/h).
4. Transaction unique : verrouillage par identifiant croissant, échange des propriétaires, lignes `economy_audit`, lignes outbox.
5. Après le commit : `DEL` sur les deux clés Redis.
6. Endpoint `/v2/` avec `Idempotency-Key`, erreurs `problem+json` et état résultant en réponse. Le tout est derrière un drapeau `flagd` désactivé.
7. Tests : Testcontainers MariaDB, Pact, concurrence (rejeu et échanges croisés), couverture domaine ≥ 80 %, et test de charge si le trafic dépasse 20 requêtes/s.
8. Observabilité : métriques `inventory_trades_*`, tableau de bord et alerte à 1 %.
9. Déploiement un mardi ou un jeudi, entre 10 h et 16 h, puis activation progressive du drapeau.

**Informations manquantes :** le chemin et le contrat exacts de l'endpoint ; le nom et le format de l'événement d'échange (nouveau, ou deux événements `item_removed` / `item_granted`) ; le schéma propriétaire et la structure de `economy_audit` ; le mode de comptage du quota (1 ou 2 transferts par échange) ; la portée d'authentification requise (seul `inventory:write` est documenté pour les attributions) ; la gestion de l'expiration ou de la confirmation par les deux joueurs ; le trafic attendu (qui déclenche le test de charge au-delà de 20 requêtes/s) ; le lien avec `wallet-svc` si une compensation monétaire est prévue.