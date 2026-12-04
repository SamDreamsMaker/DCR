**Note de cadrage : classement saisonnier (leaderboard)**

## Contraintes
- **Source des résultats** : l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste `player_id`/`score`) est « la seule source autorisée » pour les autres services (svc-match). Le service de classement ne doit donc pas lire le schéma `match`.
- **Livraison** : au moins une fois (svc-match, adr-outbox). Il faut dédupliquer sur `match_id`. L'ordre n'est garanti que pour un même agrégat.
- **Volumétrie** : environ 40 parties terminées par seconde en pointe (svc-match).
- **Accès des serveurs de jeu** : aucun accès direct à MariaDB ou Redis. Tout passe par `gateway` (backend-rules, règle 1).
- **Propriété des données** : un service, un schéma. Aucune jointure ni clé étrangère entre schémas (backend-rules, db-mariadb).
- **API** : nouvelles routes sous `/v2/` (le `/v1/` est gelé), ressources au pluriel en anglais, pagination par curseur avec 100 éléments au maximum par page. Limite de 50 requêtes/s par jeton de serveur de jeu, au-delà `429`. Identifiants opaques (api-conventions).
- **Appels entre services** : délai maximal de 800 ms, 2 tentatives au plus (backend-rules, règle 3).
- **Stockage** : MariaDB 10.11 est la source de vérité. Redis n'est jamais une source de vérité.
- **Redis** : TTL de 300 s au maximum. Un `ZSET` de classement peut aller jusqu'à 3 600 s, à condition qu'une tâche de reconstruction depuis MariaDB existe. Clés nommées `{service}:{entité}:{id}`, valeur de 64 Ko au maximum, `DEL` à l'écriture (cache-redis).
- **MariaDB** : transactions de 2 s au maximum. Colonnes `created_at` et `updated_at` obligatoires. Migrations Flyway relues par un second développeur. Index obligatoire pour toute requête de plus de 10/s. Verrous pris par identifiant croissant. Procédures stockées interdites (db-mariadb).
- **Événements** : toute écriture et son événement sont écrits dans la même transaction, via une table `*_outbox` (ADR-007). Les lignes d'outbox publiées sont purgées après 7 jours. Chaque événement porte `schema_version` (ADR-010).
- **Idempotence** : `Idempotency-Key` obligatoire sur les endpoints qui modifient un état, conservée 24 h (backend-rules).
- **Dates** : stockées et transmises en UTC (ADR-004).
- **RGPD** : le pseudonyme n'est pas stocké hors `profile-svc`, seul `player_id` l'est. Il est demandé à `profile-svc` à l'affichage. Sur `profile.deleted`, suppression ou anonymisation sous 30 jours (data-privacy).

## Composants et données impactés
- **`match-svc`** : producteur de `match.finished`, sans modification de schéma a priori.
- **Nouveau service ou module de classement** : la documentation ne dit pas s'il s'agit d'un nouveau service ou d'une extension de `match-svc`. Dans les deux cas il faut un schéma MariaDB propre, sa table `*_outbox` et un abonnement à `nebula.events` (NATS JetStream, ADR-014).
- **Stockage du classement** : MariaDB (source de vérité) avec, en option, un `ZSET` Redis comme projection.
- **`gateway`** : routage des nouvelles routes `/v2/` pour les serveurs de jeu.
- **`profile-svc`** : fournit les pseudonymes et émet `profile.deleted`.
- **Observabilité** : p95 inférieur à 250 ms à `gateway`, métriques préfixées, tableau de bord, alerte à 1 % d'erreurs sur 5 min (ops-observability).

## Risques de régression
- **Doublons de `match.finished`** : sans déduplication sur `match_id`, les scores sont comptés deux fois.
- **Charge** : 40 parties/s en pointe, soit des écritures concentrées sur peu de lignes. Il y a un risque d'interblocage et de dépassement des 2 s de transaction. Test de charge obligatoire au-delà de 20 req/s (qa-testing).
- **Cache** : un TTL Redis supérieur à 3 600 s, ou sans tâche de reconstruction, enfreint les règles.
- **Déploiement blue/green** : migration en expand/contract sur deux livraisons, avec retour arrière en moins de 5 min (ops-deploy).
- **RGPD** : un classement qui stocke le pseudonyme, ou qui ignore `profile.deleted`.
- **Limite de débit** : les serveurs de jeu peuvent atteindre le plafond de 50 req/s, donc des `429`.

## Plan d'implémentation
1. Trancher le périmètre (nouveau service ou extension de `match-svc`) et les règles de saison. Un ADR est nécessaire en cas de dérogation.
2. Écrire la migration Flyway : tables de scores par saison et par joueur, table de déduplication sur `match_id`, table outbox.
3. Écrire le consommateur de `match.finished`, idempotent, avec transaction courte et verrous par identifiant croissant.
4. Exposer `GET /v2/...` avec pagination par curseur, derrière `gateway`. Ajouter la projection Redis `ZSET` (TTL de 3 600 s au maximum) et sa tâche de reconstruction depuis MariaDB.
5. Traiter `profile.deleted` sous 30 jours et récupérer les pseudonymes auprès de `profile-svc`.
6. Écrire les tests (Testcontainers MariaDB, Pact, concurrence en parallèle, charge), puis le tableau de bord et l'alerte.
7. Livrer derrière un drapeau `flagd` désactivé par défaut, nommé `<service>.<fonctionnalité>`. Mise en production le mardi ou le jeudi, de 10 h à 16 h.

**Informations manquantes :** durée de conservation des classements des saisons terminées (aucun document consulté ne la fixe, il faut une décision produit ou données) ; définition et durée d'une saison ; règles de calcul du classement (agrégation, égalités, modes pris en compte) ; choix entre nouveau service et extension de `match-svc` ; durée de rétention des `match_results` ; trafic attendu des lectures par les serveurs de jeu.