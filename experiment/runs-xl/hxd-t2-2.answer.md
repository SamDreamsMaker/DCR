**Note de cadrage : classement saisonnier (leaderboard)**

## Contraintes
- **Source des résultats** : l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste de `player_id` et `score`) est « la seule source autorisée » pour les autres services (svc-match). Pas de lecture du schéma `match` (backend-rules n°2, db-mariadb : aucune jointure ni clé étrangère entre schémas).
- **Livraison au moins une fois** : il faut dédupliquer sur `match_id` (svc-match, adr-outbox). L'ordre n'est garanti que pour un même agrégat.
- **Débit** : environ 40 parties terminées par seconde en pointe (svc-match).
- **Stockage** : MariaDB 10.11 est la source de vérité, avec un schéma propre au service (backend-rules n°2). Redis n'est jamais une source de vérité (backend-rules n°6). Un `ZSET` de classement peut avoir un TTL de 3 600 s au maximum, au lieu de 300 s, à condition qu'une tâche de reconstruction depuis MariaDB existe (cache-redis). Clés au format `{service}:{entité}:{identifiant}`. Valeur limitée à 64 Ko. Invalidation par `DEL` après commit.
- **Accès des serveurs de jeu** : uniquement via `gateway`, jamais directement vers MariaDB ou Redis (backend-rules n°1). Nouvelle route sous `/v2/`, pagination par curseur avec 100 éléments au maximum, erreurs en `application/problem+json`, 50 req/s par jeton (api-conventions). Une nouvelle portée, par exemple une portée de lecture du classement, doit être ajoutée à `gateway/scopes.yaml` et validée par l'équipe sécurité. Les portées actuelles sont `match:read` et d'autres, sans portée de classement (api-auth). Le joueur concerné figure dans le chemin ou le corps de la requête, jamais déduit du jeton.
- **Base de données** : transaction de 2 s au maximum, colonnes `created_at` et `updated_at` sur toute table, migrations Flyway relues par un second développeur, index obligatoire pour toute requête de plus de 10 fois par seconde, pas de procédures stockées (db-mariadb).
- **Événements** : toute modification d'état et son événement sont écrits dans la même transaction, via l'outbox (backend-rules n°5, adr-outbox).
- **Données personnelles** : stocker uniquement `player_id`, pas le pseudonyme, qu'on demande à `profile-svc` à l'affichage. Sur `profile.deleted`, suppression ou anonymisation sous 30 jours (data-privacy).
- **Livraison** : drapeau `flagd` nommé `<service>.<fonctionnalité>`, désactivé par défaut, supprimé au plus tard 60 jours après activation complète (ops-deploy, adr-flags). Migrations rétrocompatibles en expand/contract sur deux livraisons. Mises en production le mardi et le jeudi, de 10 h à 16 h.
- **Tests** : Testcontainers avec une vraie MariaDB, tests de contrat Pact, test de charge si le trafic dépasse 20 req/s, couverture d'au moins 80 % sur le domaine, test de concurrence en parallèle pour l'idempotence (qa-testing).

## Composants et données impactés
- **Service porteur** : non défini dans la documentation. Il faut soit un nouveau service avec son schéma, soit une extension de `match-svc`. Un service consommateur de `match.finished` aurait son schéma, ses tables de scores saisonniers, une table de déduplication par `match_id` et sa table outbox.
- `gateway` : nouvelle route `/v2/` et nouvelle portée dans `scopes.yaml`.
- Redis : projection `ZSET` du classement, reconstruite depuis MariaDB.
- `profile-svc` : fournit les pseudonymes à l'affichage, et `profile.deleted` déclenche la purge.
- Flux `nebula.events` : consommation de `match.finished` et, éventuellement, publication d'événements de fin de saison.
- Entrepôt analytique : conserve les événements bruts 24 mois (data-analytics). Il ne peut pas servir de source pour la fonctionnalité en jeu.

## Risques de régression
- Charge ajoutée sur `gateway` et sur le flux : environ 40 résultats de parties par seconde, avec jusqu'à plusieurs joueurs par partie. Le nombre de joueurs par partie n'est pas documenté ici.
- Doublons de `match.finished` : sans déduplication, les scores sont comptés deux fois.
- Verrous et interblocages sur les lignes de score : respecter l'ordre de verrouillage par identifiant croissant et la limite de 2 s par transaction.
- Un TTL de 3 600 s sans tâche de reconstruction viole cache-redis.
- Une migration non rétrocompatible bloque le retour arrière, qui doit rester possible en moins de 5 minutes (ops-deploy).
- Une portée mal déclarée expose le classement à des serveurs non autorisés.
- Le pseudonyme stocké hors de `profile-svc` enfreint le RGPD.

## Plan d'implémentation
1. Trancher le service porteur et rédiger un ADR si une dérogation est nécessaire.
2. Migration Flyway en expand : tables de scores saisonniers, de déduplication et outbox.
3. Consommateur idempotent de `match.finished`, avec agrégation par saison.
4. Endpoint `/v2/` de lecture avec pagination par curseur, projection `ZSET` et tâche de reconstruction, nouvelle portée validée par l'équipe sécurité.
5. Gestion de `profile.deleted`, avec suppression ou anonymisation sous 30 jours.
6. Tests : intégration, Pact, charge et concurrence.
7. Mise en production derrière un drapeau `flagd`, un mardi ou un jeudi entre 10 h et 16 h, puis activation progressive.

**Rétention des classements de saisons terminées** : la documentation ne donne aucune durée. Les seules durées voisines sont les sauvegardes (35 jours, ops-backup), l'entrepôt (24 mois, data-analytics) et l'outbox (7 jours, adr-outbox). Aucune ne s'applique à ce cas, donc je ne tranche pas.

Informations manquantes : durée de conservation des classements des saisons terminées ; définition de la saison (durée, dates, bascule) ; règle de calcul du classement (agrégation des scores, départage, modes inclus) ; service propriétaire du classement ; nombre de joueurs par partie ; nom de la portée à créer ; trafic attendu en lecture ; sort des classements lors d'une suppression de compte.