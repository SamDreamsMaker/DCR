**Note de cadrage : classement saisonnier des joueurs (leaderboard)**

## Contraintes

- **Source des résultats** : `match.finished` (`match_id`, `mode`, `finished_at`, liste `player_id`/`score`) est « la seule source autorisée » pour les autres services (`services/matchmaking.md`). Le nouveau service ne lit donc pas le schéma `match` (`architecture/regles-backend.md`, règle 2).
- **Livraison** : au moins une fois. Il faut dédupliquer sur `match_id` (`matchmaking.md`, ADR-007). L'ordre n'est garanti que pour un même agrégat.
- **Volumétrie** : environ 40 parties terminées par seconde en pointe (`matchmaking.md`).
- **Stockage** : MariaDB 10.11 est la source de vérité, avec un schéma propre au service (règle 2). Redis n'est qu'un cache (`data/redis.md`, règle 6). Les `ZSET` de classement ont un TTL de 3 600 s maximum, contre 300 s pour les autres clés. Ils exigent une tâche de reconstruction depuis MariaDB. Les clés suivent `{service}:{entité}:{identifiant}` et leurs valeurs font 64 Ko au plus.
- **MariaDB** (`data/mariadb.md`) :
  - transaction de 2 s maximum ;
  - verrous pris par identifiant croissant ;
  - colonnes `created_at` et `updated_at` sur toute table ;
  - migrations Flyway relues par un second développeur ;
  - index obligatoire pour toute requête de plus de 10 par seconde ;
  - pas de jointure ni de clé étrangère entre schémas.
- **Accès des serveurs de jeu** : uniquement via `gateway`, jamais directement à MariaDB ni à Redis (règle 1). Les appels entre services passent par `gateway`, avec 800 ms maximum et 2 tentatives (règle 3).
- **API** (`api/conventions.md`) :
  - route sous `/v2/` (`/v1/` est gelé) ;
  - pagination par curseur, 100 éléments par page au maximum ;
  - limite de 50 requêtes par seconde par jeton ;
  - erreurs en `application/problem+json` ;
  - identifiants opaques.
- **Authentification** (`api/authentification.md`) : une nouvelle portée, par exemple `leaderboard:read`, doit être ajoutée à `gateway/scopes.yaml` et validée par l'équipe sécurité. Les portées existantes sont `match:read` et `match:write`. Le joueur est passé dans le chemin ou le corps de la requête, jamais déduit du jeton.
- **Données personnelles** (`data/donnees-personnelles.md`) : on ne stocke que `player_id`. Le pseudonyme est demandé à `profile-svc` à l'affichage. Sur `profile.deleted`, les données du joueur sont supprimées ou anonymisées sous 30 jours.
- **Qualité** :
  - p95 inférieur à 250 ms à `gateway` (`ops/observabilite.md`) ;
  - tableau de bord et alerte à 1 % d'erreurs sur 5 minutes ;
  - Testcontainers, tests Pact, couverture de 80 % sur le domaine (`qualite/tests.md`) ;
  - test de charge si le trafic dépasse 20 requêtes par seconde ;
  - test de concurrence pour l'idempotence.
- **Déploiement** (`ops/deploiement.md`) : migrations expand/contract compatibles avec le blue/green, drapeau `flagd` désactivé par défaut (nommé `<service>.<fonctionnalité>`, ADR-011, supprimé 60 jours après activation complète), mise en production le mardi ou le jeudi de 10 h à 16 h, retour arrière en moins de 5 minutes.

## Composants et données impactés

- Nouveau service (nom à décider, avec son schéma) : consomme `match.finished` sur `nebula.events`, tient des tables de scores par saison et par joueur, et une table de déduplication sur `match_id`.
- `gateway` : nouvelles routes `/v2/...` en lecture, et `scopes.yaml`.
- Redis : projection en `ZSET`, avec reconstruction depuis MariaDB.
- `profile-svc` : fournit les pseudonymes, et `profile.deleted` à consommer.
- `match-svc` : aucun changement attendu, `match.finished` suffit.
- SDK Unreal et contrats OpenAPI : non lus dans le détail.

## Risques de régression

- Lecture directe de `match_results` : violation de la règle 2. Il faut passer par l'événement.
- Doublons de `match.finished` : score compté deux fois si la déduplication manque.
- Pic de 40 parties par seconde : verrous et transactions de plus de 2 s si les mises à jour du classement sont mal conçues.
- `ZSET` périmé (TTL de 3 600 s) ou sans reconstruction : classement faux.
- Sur `gateway`, une limite de 50 requêtes par seconde peut peser sur les serveurs de jeu qui consultent le classement.
- Pseudonymes stockés ou journalisés : non-conformité RGPD.
- Migration non rétrocompatible : bascule blue/green cassée.

## Plan d'implémentation

1. Décider du service porteur, du schéma et de la portée (ADR si dérogation).
2. Écrire la migration Flyway (expand), avec scores, déduplication et index.
3. Consommer `match.finished` de façon idempotente.
4. Construire la projection Redis et sa tâche de reconstruction.
5. Exposer les routes `/v2/` paginées par curseur, ajouter la portée, écrire les tests Pact.
6. Traiter `profile.deleted` et récupérer les pseudonymes auprès de `profile-svc`.
7. Ajouter métriques, tableau de bord, alerte et test de charge.
8. Livrer derrière un drapeau `flagd` désactivé par défaut, en mise en production le mardi ou le jeudi.

Informations manquantes : **durée de conservation des classements des saisons terminées**. Aucun document ne la précise (recherche « saison/classement » sans résultat hors `redis.md`). Elle est aussi absente des documents sur les schémas, la rétention des données et les sauvegardes, que je n'ai pas lus. Manquent aussi : la définition d'une saison (durée, calendrier, règles de calcul des points), le service propriétaire du classement, le trafic de lecture attendu, et la politique de rétention propre au nouveau schéma.