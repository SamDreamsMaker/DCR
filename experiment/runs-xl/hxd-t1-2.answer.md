**Note de cadrage : échange d'objets (trade) dans `inventory-svc`**

## Contraintes

**Propriété et invariants** (svc-inventory)
- Un exemplaire a exactement un propriétaire à tout instant. Les deux changements de propriétaire doivent donc être atomiques.
- Un exemplaire avec `locked = 1` ne peut être ni vendu ni cédé. Il faut refuser l'échange si l'un des deux exemplaires est verrouillé.
- Un joueur possède au plus 500 exemplaires. Comme l'échange est 1 contre 1, le quota ne bouge pas, mais il faut quand même le vérifier.

**Anti-triche** (sec-anticheat)
- Le backend fait autorité : aucun propriétaire n'est accepté sans vérification en base.
- Chaque transfert est inscrit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction.
- Conservation de `economy_audit` : 400 jours.
- Plafond : 20 transferts par joueur et par heure. Au-delà, réponse `429` avec le code `TRANSFER_RATE_LIMITED`.
- Un compte créé depuis moins de 72 heures ne peut ni donner ni recevoir d'objet.

**Architecture** (backend-rules, api-conventions, api-auth)
- Le serveur de jeu passe par `gateway`, jamais directement par MariaDB ou Redis.
- Pas d'accès à un autre schéma. La date de création du compte vient de `profile-svc`, par appel via `gateway` (délai maximal 800 ms, 2 tentatives au plus).
- `Idempotency-Key` obligatoire. La clé et sa réponse sont conservées 24 h.
- La route est créée sous `/v2/`, avec des noms de ressources au pluriel et en anglais. Les erreurs suivent le format `application/problem+json` avec un `code` stable. L'endpoint renvoie l'état résultant.
- Limite de débit : 50 requêtes par seconde et par jeton.
- Les deux joueurs sont transmis dans le chemin ou le corps de la requête, jamais déduits du jeton. Le jeton est un JWT de 15 minutes.

**Base de données** (db-mariadb)
- Isolation `REPEATABLE READ`. Transaction de 2 s au maximum.
- Les verrous `FOR UPDATE` sur plusieurs lignes de `item_instances` se prennent par identifiant croissant, quel que soit l'ordre A/B.
- Toute migration est écrite avec Flyway, avec les colonnes `created_at` et `updated_at`.

**Événements et cache** (adr-outbox, cache-redis, svc-inventory)
- Les événements sont écrits dans `inventory_outbox` dans la même transaction. `outbox-relay` les lit toutes les 500 ms. La livraison est au moins une fois, donc les consommateurs doivent être idempotents.
- Après le commit, il faut faire un `DEL` de `inventory:player:{playerId}` pour chacun des deux joueurs. Cette clé est mise en cache 60 s.

**Livraison** (ops-deploy, adr-flags, ops-observability, qa-testing)
- Un drapeau flagd désactivé par défaut, nommé `inventory.<fonctionnalité>`.
- Une migration expand/contract rétrocompatible, avec un retour arrière en moins de 5 minutes.
- Mise en production le mardi et le jeudi, de 10 h à 16 h.
- Latence p95 inférieure à 250 ms mesurée à `gateway`. Alerte à 1 % d'erreurs sur 5 minutes. Métriques préfixées `inventory_`.
- Tests : Testcontainers, Pact, tests de concurrence en parallèle, couverture de 80 % sur le domaine.

## Composants et données impactés

- `inventory-svc`, avec une nouvelle route `POST /v2/.../trades`. Le chemin exact n'est pas défini dans la documentation.
- Table `item_instances` : mise à jour de `owner_player_id` pour les deux lignes.
- `inventory_outbox` : événements d'échange.
- `economy_audit` : une ligne par transfert. Le schéma qui l'héberge n'est pas précisé.
- Redis : clés `inventory:player:{A}` et `inventory:player:{B}`.
- `gateway` : portée dans `gateway/scopes.yaml`, validée par l'équipe sécurité.
- `profile-svc`, pour l'âge du compte. `outbox-relay` et le flux `nebula.events`.
- Flagd et le tableau de bord.

## Risques de régression

- **Cache** : c'est la première source de régressions. Oublier l'invalidation d'un des deux joueurs laisse un inventaire périmé pendant 60 s.
- **Interblocage** : un verrouillage dans l'ordre A puis B, au lieu de l'identifiant croissant, peut provoquer des interblocages.
- **Transaction trop longue** : l'appel à `profile-svc` ne doit pas se faire dans la transaction, qui est limitée à 2 s.
- **Rejeu** : sans `Idempotency-Key`, un rejeu produirait un double échange.
- **Quota** : un compteur à 20 transferts par heure mal défini (qui compte, un échange compte-t-il pour les deux joueurs ?) peut bloquer à tort.
- **Objets verrouillés** : un exemplaire `locked = 1` ne doit jamais être échangé.
- **Blue/green** : deux versions coexistent pendant la bascule. Une migration non rétrocompatible casserait l'ancienne version.
- **Consommateurs d'événements** : ils doivent supporter les doublons.

## Plan d'implémentation

1. Obtenir les décisions manquantes (voir ci-dessous) et ouvrir la demande de portée à l'équipe sécurité.
2. Écrire la migration Flyway en expand (si une colonne ou une table est nécessaire), derrière le drapeau `inventory.<fonctionnalité>`.
3. Implémenter la transaction unique :
   - verrouiller les deux lignes par identifiant croissant ;
   - vérifier la propriété, `locked`, le quota de 500 et l'âge du compte (contrôlé avant la transaction) ;
   - échanger les propriétaires ;
   - écrire `economy_audit` et `inventory_outbox`.
4. Après le commit, faire un `DEL` des deux clés de cache.
5. Ajouter l'idempotence, le plafond de 20 par heure avec `TRANSFER_RATE_LIMITED`, et l'erreur `problem+json`.
6. Tests : Testcontainers, Pact, échanges concurrents (les deux sens A↔B en parallèle, rejeu de la même clé), charge si le trafic dépasse 20 requêtes par seconde.
7. Ajouter les métriques, le tableau de bord et l'alerte.
8. Déployer le mardi ou le jeudi entre 10 h et 16 h, drapeau désactivé. L'activer progressivement, puis retirer le drapeau au plus tard 60 jours après l'activation complète.

**Informations manquantes :** le chemin et le schéma exacts de la route d'échange ; la portée à utiliser (`inventory:write` ou une nouvelle portée) ; les noms et schémas des nouveaux événements (seuls `inventory.item_granted` et `inventory.item_removed` existent) ; le schéma qui héberge `economy_audit` ; la façon de compter un échange dans le plafond de 20 par heure ; le trafic attendu ; la méthode d'obtention de l'âge du compte via `profile-svc` ; la gestion des échanges déjà acceptés ou en attente (la documentation ne décrit qu'une opération synchrone).