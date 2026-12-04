**Note de cadrage : échange d'objets (« trade ») dans `inventory-svc`**

## Contraintes

**Invariants de l'inventaire** (svc-inventory)
- Un exemplaire a exactement un propriétaire à tout instant. L'échange doit donc être atomique.
- Un exemplaire avec `locked = 1` (équipé en partie classée) ne peut être ni vendu ni cédé. Les deux exemplaires doivent être vérifiés.
- Un joueur possède au plus 500 exemplaires. Un échange 1 contre 1 laisse les totaux inchangés, mais il faut quand même vérifier la limite.

**Anti-triche** (sec-anticheat)
- Le backend fait autorité. Propriétaires et exemplaires sont vérifiés en base. Rien n'est accepté tel quel du serveur de jeu.
- Chaque transfert est inscrit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction. Les lignes sont conservées 400 jours.
- Plafond de 20 transferts par joueur et par heure. Au-delà, réponse `429` avec le code `TRANSFER_RATE_LIMITED`.
- Un compte créé depuis moins de 72 h ne peut ni donner ni recevoir d'objet.

**Règles backend** (backend-rules, api-conventions)
- Le serveur de jeu passe uniquement par `gateway`, jamais par MariaDB ni Redis.
- Les appels inter-services ont un délai maximal de 800 ms et au plus 2 tentatives.
- L'en-tête `Idempotency-Key` est obligatoire. La clé et sa réponse sont conservées 24 h.
- La nouvelle route est sous `/v2/` (le `/v1/` est gelé), en ressources plurielles anglaises. Les erreurs sont en `application/problem+json` avec un `code` stable. La réponse renvoie l'état résultant.
- Limite de 50 requêtes par seconde et par jeton de serveur de jeu.
- Les identifiants exposés sont des chaînes opaques.

**Données** (db-mariadb, cache-redis, adr-outbox)
- Une transaction dure 2 s au maximum, en `REPEATABLE READ`.
- Les verrous `SELECT ... FOR UPDATE` sont pris par identifiant croissant. Les deux `item_instances` doivent être triées par `id` avant verrouillage.
- Un service ne touche qu'à son propre schéma. Les procédures stockées sont interdites.
- Toute table a `created_at` et `updated_at`. Les migrations sont en Flyway, relues par un second développeur.
- Les événements vont dans `inventory_outbox`, dans la même transaction. `outbox-relay` les lit toutes les 500 ms et les publie sur `nebula.events`. La livraison est au moins une fois, donc les consommateurs doivent être idempotents. L'ordre n'est garanti que par agrégat. Une ligne publiée est purgée après 7 jours.
- Après le commit, `DEL` de la clé `inventory:player:{id}` des deux joueurs. Le TTL du cache est de 60 s (maximum autorisé : 300 s).

**Livraison** (ops-deploy, ops-observability, qa-testing)
- Déploiement blue/green : migration rétrocompatible en expand/contract (deux livraisons). Fonctionnalité derrière un drapeau `flagd`, désactivé par défaut.
- Fenêtres de mise en production : mardi et jeudi, de 10 h à 16 h. Retour arrière en moins de 5 minutes.
- Objectif p95 < 250 ms à `gateway`. Métriques préfixées `inventory_`. Journaux avec `player_id` uniquement. Tableau de bord et alerte à 1 % d'erreurs sur 5 minutes.
- Tests : Testcontainers MariaDB (bases en mémoire interdites), contrat Pact, couverture domaine d'au moins 80 %. Un test de charge est requis au-delà de 20 requêtes par seconde. Les règles de concurrence sont testées avec deux requêtes en parallèle.

## Composants et données impactés
- `inventory-svc` : nouvelle route `POST /v2/trades` (nom à confirmer). Aucun contrat n'existe dans la documentation.
- Tables : `item_instances` (changement de `owner_player_id` sur deux lignes), `inventory_outbox`, `economy_audit`. Le propriétaire de `economy_audit` n'est pas précisé.
- Événements : `inventory.item_granted` et `inventory.item_removed` existent déjà. Aucun événement d'échange n'est documenté.
- Redis : clés `inventory:player:{A}` et `inventory:player:{B}`.
- `gateway` et les serveurs de jeu (client de la nouvelle API, contrat Pact).
- Un scope OAuth est à définir. Seul `inventory:write` est documenté pour les attributions.

## Risques de régression
- **Cache** : c'est la première source de régressions selon svc-inventory. Oublier un seul des deux joueurs laisse un inventaire périmé jusqu'à 60 s.
- **Interblocage** : deux échanges croisés A↔B qui verrouillent dans un ordre différent. Le tri par `id` croissant est obligatoire.
- **Transaction trop longue** : elle est tuée au-delà de 2 s, ce qui laisse un échange à moitié fait si l'atomicité n'est pas garantie.
- **Rejeu** : un rejeu sans `Idempotency-Key` ou avec des événements dupliqués (livraison au moins une fois) peut produire un double échange.
- **Quota** : le plafond de 20 transferts par heure s'applique-t-il au demandeur ou aux deux joueurs ? Un mauvais comptage fausse le `429`.
- **Déploiement blue/green** : une migration non rétrocompatible casse la coexistence des deux versions.
- **Consommateurs de `item_removed` et `item_granted`** : un échange pourrait les déclencher comme une suppression ou une attribution réelle (voir Informations manquantes).

## Plan d'implémentation
1. Trancher les points ouverts (événements, quota, scope) et rédiger le contrat OpenAPI et Pact.
2. Migration Flyway expand (si nécessaire) et drapeau `flagd` désactivé.
3. Domaine : validations (propriété, `locked`, limite de 500, compte de plus de 72 h, plafond de 20 par heure).
4. Transaction unique : verrous par `id` croissant, échange des propriétaires, ligne `economy_audit`, lignes `inventory_outbox`. Le tout doit tenir en moins de 2 s.
5. Après le commit : `DEL` des deux clés de cache.
6. Idempotence (`Idempotency-Key`, 24 h) et erreurs `problem+json`.
7. Observabilité : métriques, tableau de bord, alerte.
8. Tests : Testcontainers, Pact, concurrence avec deux requêtes en parallèle (échanges croisés), charge si le trafic dépasse 20 requêtes par seconde.
9. Mise en production un mardi ou un jeudi entre 10 h et 16 h, flag activé progressivement.

**Informations manquantes :** événement(s) d'échange à publier (le schéma d'événements n'est pas consulté), propriétaire et schéma de `economy_audit`, règle de comptage du quota (un joueur ou les deux, un échange compte-t-il pour 1 ou 2 transferts), scope d'autorisation, trafic attendu, gestion des échanges refusés ou expirés (aucun protocole de consentement documenté), interaction avec `svc-wallet`, `svc-shop` et `ui-inventaire-ui` (non consultés), nom exact de la route.