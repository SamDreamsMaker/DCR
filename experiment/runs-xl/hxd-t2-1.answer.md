# Note de cadrage : classement saisonnier (leaderboard)

## Contraintes

- **Origine des résultats** : uniquement l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste `player_id`/`score`). `svc-match` en fait « la seule source autorisée » pour les résultats. Lire le schéma `match` directement est interdit (`backend-rules` n°2, un service = un schéma).
- **Livraison** : au moins une fois (`svc-match`, ADR-007). Il faut dédupliquer sur `match_id`. L'ordre n'est garanti que pour un même agrégat.
- **Stockage** :
  - La source de vérité est MariaDB 10.11, dans le schéma du service propriétaire. Redis n'est jamais une source de vérité (`backend-rules` n°6, `cache-redis`).
  - Le classement peut être projeté dans un `ZSET` Redis avec un TTL jusqu'à 3 600 s (le maximum normal est 300 s). Cela exige une tâche de reconstruction depuis MariaDB. Les clés suivent `{service}:{entité}:{identifiant}`, et une valeur fait au plus 64 Ko.
  - Chaque table a `created_at` et `updated_at`. Il n'y a ni jointure ni clé étrangère entre schémas (`db-mariadb`). Les transactions durent 2 s au maximum, et les migrations Flyway sont relues par un second développeur.
- **Accès des serveurs de jeu** : uniquement via `gateway`, jamais directement à MariaDB ni à Redis (`backend-rules` n°1). Les routes sont créées sous `/v2/`, avec pagination par curseur (100 éléments au maximum) et erreurs en `application/problem+json`. La limite est de 50 req/s par jeton (`api-conventions`). Les noms de ressources sont au pluriel et en anglais.
- **Authentification** : mTLS plus JWT de 15 min. Les portées existantes sont `match:read` et `match:write`. Toute nouvelle portée va dans `gateway/scopes.yaml` et doit être validée par l'équipe sécurité (`api-auth`). Le joueur est transmis dans le chemin ou le corps, jamais déduit du jeton.
- **RGPD** (`data-privacy`) :
  - Le classement ne stocke que `player_id`. Le pseudonyme est demandé à `profile-svc` à l'affichage.
  - Sur `profile.deleted`, les données du joueur doivent être supprimées ou anonymisées sous 30 jours.
  - Les journaux ne contiennent jamais de pseudonyme (`ops-observability`).
- **Appels inter-services** : via `gateway`, avec 800 ms de délai maximal et 2 tentatives au plus (`backend-rules` n°3).
- **Événements** : tout événement émis porte `schema_version` (ADR-010). Il est écrit via la table outbox dans la même transaction (ADR-007). `outbox-relay` lit les tables toutes les 500 ms, et les lignes publiées sont purgées après 7 jours.
- **Idempotence** : les endpoints de modification exigent `Idempotency-Key`, conservée 24 h (`backend-rules` n°4).
- **Livraison** :
  - La fonctionnalité est derrière un drapeau `flagd`, désactivé par défaut.
  - Les migrations sont rétrocompatibles (expand/contract en deux livraisons).
  - Les mises en production ont lieu le mardi et le jeudi, de 10 h à 16 h.
  - Le retour arrière prend moins de 5 min (`ops-deploy`).
- **Qualité** :
  - Tests d'intégration sur une vraie base (Testcontainers) et tests de contrat Pact pour les endpoints consommés par les serveurs de jeu.
  - Test de charge au-delà de 20 req/s, et couverture domaine d'au moins 80 %.
  - Tests de concurrence en parallèle pour l'idempotence et les verrous (`qa-testing`).
  - Objectif p95 < 250 ms à `gateway`, métriques Prometheus préfixées, tableau de bord et alerte d'erreurs à 1 % sur 5 min (`ops-observability`).
- **Analytique** : les tableaux de bord et l'entrepôt ne servent jamais de source pour une fonctionnalité en jeu (`data-analytics`). Ils ne peuvent donc pas alimenter le classement.

## Composants et données impactés

- **`match-svc`** : l'événement `match.finished` existe déjà et suffit comme source. Aucun changement n'est a priori nécessaire, sauf si la saison doit y figurer (voir Informations manquantes).
- **Service propriétaire du classement** : la documentation ne dit pas lequel. Ce serait soit un nouveau service avec son propre schéma, soit une extension de `match-svc`. Le consommateur de `match.finished` doit dédupliquer sur `match_id`. Il lui faut des tables de scores par saison et par joueur, ainsi qu'une table des identifiants déjà traités.
- **Redis** : `ZSET` de projection, TTL ≤ 3 600 s, plus une tâche de reconstruction.
- **`gateway`** : nouvelles routes `/v2/…` en lecture et une portée à ajouter dans `scopes.yaml`. La portée `match:read` existe, mais rien ne dit qu'elle convient.
- **`profile-svc`** : fournit les pseudonymes et émet `profile.deleted`, que le service de classement doit consommer.
- **Flux `nebula.events`** (NATS JetStream, ADR-014) : abonnement du nouveau consommateur.
- **SDK Unreal** : à adapter côté client.

## Risques de régression

- **Doublons** : un `match.finished` rejoué fausserait les scores si la déduplication manque. Avec environ 40 parties terminées par seconde en pointe (`svc-match`), la charge d'écriture est significative. Elle est à vérifier contre la limite de 2 s par transaction et contre l'ordre de verrouillage par identifiant croissant (`db-mariadb`).
- **Redis périmé** : un TTL de 3 600 s sans invalidation donne un classement potentiellement ancien. L'invalidation à l'écriture se fait par `DEL` (`cache-redis`) ; cela peut coûter cher si les mises à jour sont fréquentes.
- **Suppression de compte** : un joueur supprimé doit disparaître du classement, y compris du cache Redis, dans un délai de 30 jours.
- **Déploiement blue/green** : deux versions coexistent, donc les migrations doivent rester rétrocompatibles.
- **Limite de débit** : 50 req/s par jeton, avec un risque de `429` si les serveurs consultent le classement trop souvent.

## Plan d'implémentation

1. Décider du propriétaire du service et de la définition de la saison. Un ADR est nécessaire si une règle impérative est contournée.
2. Créer le schéma et les migrations Flyway (expand), avec une table de déduplication.
3. Mettre en place le consommateur `match.finished`, idempotent, avec une mise à jour transactionnelle des scores.
4. Ajouter la projection `ZSET`, sa tâche de reconstruction et son invalidation.
5. Exposer les endpoints `/v2/…` en curseur, avec portée, contrat Pact et objectif de latence.
6. Traiter `profile.deleted` et récupérer les pseudonymes via `profile-svc`.
7. Écrire les tests (Testcontainers, concurrence, charge), puis le tableau de bord et l'alerte.
8. Livrer derrière un drapeau `flagd`, un mardi ou un jeudi entre 10 h et 16 h.

**Informations manquantes :** la durée de conservation des classements des saisons terminées n'est documentée nulle part. Je ne la suppose pas : elle doit être décidée, et elle doit être cohérente avec le délai RGPD de 30 jours. Manquent aussi le propriétaire du service, la définition de la saison (durée, bornes, champ de saison absent de `match.finished`), la formule de classement (`rank` existe dans `match_results` mais n'est pas dans l'événement) et le volume de joueurs. Rien ne précise non plus si les scores des bots sont exclus, ni si `match:read` convient comme portée.