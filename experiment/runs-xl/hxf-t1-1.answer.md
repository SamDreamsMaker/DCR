**Note de cadrage : échange d'objets (trade) dans `inventory-svc`**

## Contraintes

**Invariants inventaire** (`svc-inventory`)
- Un exemplaire a exactement un propriétaire à tout instant. Le changement de propriétaire des deux exemplaires doit donc être atomique.
- Un exemplaire avec `locked = 1` ne peut être ni vendu ni cédé. Il faut refuser l'échange si l'un des deux l'est.
- Un joueur possède au plus 500 exemplaires. Le contrôle reste utile en cas de déséquilibre, par exemple si un joueur reçoit plus qu'il ne donne.

**Anti-triche** (`sec-anticheat`)
- Le backend fait autorité : le serveur de jeu propose, le service valide en base propriétaires et exemplaires.
- Chaque transfert est inscrit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction. Ces lignes sont conservées 400 jours.
- Plafond de 20 transferts par joueur et par heure. Au-delà : `429` avec le code `TRANSFER_RATE_LIMITED`.
- Un compte créé depuis moins de 72 heures ne peut ni donner ni recevoir.

**Règles backend** (`backend-rules`, `api-conventions`)
- Le serveur de jeu passe uniquement par `gateway`. Les appels entre services ont un délai maximal de 800 ms et 2 tentatives au plus.
- L'en-tête `Idempotency-Key` est obligatoire. La clé et sa réponse sont conservées 24 h, et un rejeu renvoie la réponse d'origine.
- Changement d'état et événement sont écrits dans la même transaction (outbox, ADR-007).
- La route est créée sous `/v2/`, avec des noms de ressources au pluriel et en anglais. Les erreurs sont en `application/problem+json` avec un `code` stable.
- Un endpoint de modification renvoie l'état résultant.
- Limite de débit : 50 requêtes/s par jeton de serveur de jeu, sinon `429`.

**Base de données** (`db-mariadb`)
- Isolation `REPEATABLE READ`. Transaction de 2 s au maximum.
- Les verrous `SELECT ... FOR UPDATE` sur plusieurs lignes d'une même table se prennent par identifiant croissant. C'est essentiel ici, car les deux exemplaires sont dans `item_instances` : il faut trier les `id` quel que soit le sens de l'échange.
- Pas de procédure stockée pour la logique métier. Les migrations Flyway sont rétrocompatibles et relues par un second développeur.

**Cache** (`cache-redis`)
- Après le commit, `DEL` de la clé `inventory:player:{playerId}` pour chaque joueur touché. Le TTL de cette clé est de 60 s (≤ 300 s).

**Livraison** (`ops-deploy`, `ops-observability`, `qa-testing`)
- Livraison derrière un drapeau `flagd` désactivé par défaut. Mise en production le mardi ou le jeudi, de 10 h à 16 h.
- Objectif p95 < 250 ms à `gateway`. Métriques préfixées `inventory_`. Tableau de bord et alerte à 1 % d'erreurs sur 5 min.
- Tests : Testcontainers MariaDB, contrat Pact, test de charge si le trafic dépasse 20 req/s, couverture domaine ≥ 80 %. Les règles de concurrence se testent avec deux requêtes en parallèle.

## Composants et données impactés

- `inventory-svc` : nouvel endpoint de trade en `/v2/`. Son chemin exact n'est pas défini dans la documentation.
- Table `item_instances` : mise à jour de `owner_player_id` pour les deux lignes.
- `inventory_outbox` : événements de l'échange. Seuls `inventory.item_granted` et `inventory.item_removed` existent. L'outbox est lue toutes les 500 ms par `outbox-relay` et publiée sur `nebula.events`. Les lignes publiées sont purgées après 7 jours.
- `economy_audit` : une ligne par transfert. Le service propriétaire de cette table n'est pas précisé.
- Redis : clés `inventory:player:{A}` et `inventory:player:{B}`.
- `gateway` et les serveurs de jeu : contrat Pact. Portée d'authentification à définir (`api-auth` non consulté).

## Risques de régression

- **Cache** : c'est la première source de régressions selon `svc-inventory`. Oublier d'invalider la clé d'un des deux joueurs laisse un inventaire périmé jusqu'à 60 s.
- **Interblocage** : deux échanges croisés A↔B qui ne verrouillent pas par `id` croissant.
- **Doubles écritures** : événement publié hors transaction, ou audit manquant.
- **Livraison au moins une fois** : les consommateurs de `inventory.item_granted` et `inventory.item_removed` risquent de traiter un échange comme un don ou une suppression réels. Il faut vérifier ce qu'ils en font.
- **Double échange concurrent** du même exemplaire, ou rejeu sans effet idempotent.
- **Dépassement des 500 exemplaires** ou échange d'un objet `locked`.
- **Transaction > 2 s** tuée par le superviseur.
- **Blue/green** : une migration non rétrocompatible casserait le retour arrière en moins de 5 min.

## Plan d'implémentation

1. Définir le contrat : route `/v2/`, corps, erreurs avec codes stables, portée. Écrire le test Pact.
2. Migration Flyway éventuelle, en expand/contract et derrière un drapeau `flagd`.
3. Logique domaine dans une seule transaction :
   - vérifier propriétaires, `locked`, limite de 500, ancienneté du compte (72 h) et plafond de 20 transferts/h ;
   - verrouiller les deux `item_instances` par `id` croissant ;
   - échanger les propriétaires ;
   - écrire `economy_audit` et l'outbox ;
   - valider.
4. Après le commit, `DEL` des deux clés de cache.
5. Idempotence sur 24 h.
6. Observabilité : métriques, tableau de bord, alerte.
7. Tests : intégration Testcontainers, concurrence (deux requêtes parallèles, échanges croisés), charge si > 20 req/s, couverture ≥ 80 %.
8. Déploiement le mardi ou le jeudi entre 10 h et 16 h, drapeau désactivé puis activé progressivement.

**Informations manquantes :** schéma exact de `economy_audit` et service propriétaire ; événement(s) à publier pour un trade (nouveau type ou réutilisation de `item_granted`/`item_removed`) ; nom de la portée d'authentification du trade ; trafic attendu ; comptage du plafond de 20/h (un échange compte-t-il pour un ou deux transferts, et pour quels joueurs) ; source de la date de création du compte ; nom du drapeau `flagd` ; ADR de dérogation éventuelle.