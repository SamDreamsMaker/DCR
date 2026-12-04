**Note de cadrage : classement saisonnier (leaderboard)**

**Contraintes**
- **Source des résultats.** `match.finished` est « la seule source autorisée » pour les autres services (`services/matchmaking.md`). Il contient `match_id`, `mode`, `finished_at` et les résultats (`player_id`, `score`). Le nouveau service ne doit pas lire le schéma `match` (`regles-backend.md`, règle 2).
- **Livraison.** Elle est au moins une fois. Le consommateur doit dédupliquer sur `match_id` (`matchmaking.md`, ADR-007). L'ordre n'est garanti que pour un même agrégat.
- **Volumétrie.** Il y a environ 40 parties terminées par seconde en pointe (`matchmaking.md`).
- **Stockage.**
  - MariaDB 10.11 est la source de vérité, avec un schéma propre au service (règle 2).
  - Redis n'est qu'un cache (`data/redis.md`, règle 6).
  - Un `ZSET` de classement peut avoir un TTL jusqu'à 3 600 s, au lieu de 300 s, si une tâche de reconstruction depuis MariaDB existe.
  - Valeur Redis de 64 Ko maximum. Clés nommées `{service}:{entité}:{identifiant}`.
  - Invalidation par `DEL` après commit.
- **MariaDB.**
  - Transaction de 2 s maximum, `REPEATABLE READ`.
  - Verrous pris par identifiant croissant.
  - Pas de jointure ni de clé étrangère entre schémas.
  - Colonnes `created_at` et `updated_at` sur chaque table.
  - Migrations Flyway `V<année><mois><jour>_<n>__description.sql`, relues par un second développeur.
  - Index obligatoire pour toute requête de plus de 10 fois par seconde.
- **Accès des serveurs de jeu.**
  - Ils passent uniquement par `gateway`, sans accès direct à MariaDB ni à Redis (règle 1).
  - Authentification par mTLS puis JWT de 15 minutes (`api/authentification.md`).
  - Chaque route déclare sa portée. Les portées existantes sont `inventory:*`, `profile:*` et `match:read/write`. Toute nouvelle portée va dans `gateway/scopes.yaml` et doit être validée par l'équipe sécurité.
  - Le joueur est passé dans le chemin ou le corps de la requête, jamais déduit du jeton.
- **API** (`api/conventions.md`).
  - Routes sous `/v2/` (`/v1/` est gelé), REST/JSON, ressources au pluriel en anglais.
  - Pagination par curseur, 100 éléments au maximum par page.
  - Limite de 50 requêtes/s par jeton, au-delà `429`.
  - Erreurs en `problem+json`.
  - Identifiants opaques.
  - Les endpoints de modification exigent `Idempotency-Key`, conservée 24 h (règle 4).
- **Observabilité** (`ops/observabilite.md`).
  - Latence p95 inférieure à 250 ms à `gateway`.
  - Métriques Prometheus préfixées par le nom du service.
  - Tableau de bord et alerte sur le taux d'erreurs (seuil de 1 % sur 5 minutes).
  - Aucun pseudonyme dans les journaux.
- **Données personnelles** (`data/donnees-personnelles.md`).
  - Le service stocke `player_id`, jamais le pseudonyme. Il le demande à `profile-svc` à l'affichage.
  - Sur `profile.deleted`, il supprime ou anonymise les données du joueur sous 30 jours.
- **Déploiement** (`ops/deploiement.md`, ADR-011).
  - Blue/green avec migrations expand/contract en deux livraisons.
  - Drapeau `flagd` désactivé par défaut, nommé `<service>.<fonctionnalité>`, supprimé 60 jours au plus après activation complète.
  - Mises en production le mardi et le jeudi, de 10 h à 16 h. Retour arrière en moins de 5 minutes.
- **Tests** (`qualite/tests.md`).
  - Testcontainers MariaDB, sans base simulée.
  - Tests de contrat Pact pour les endpoints consommés par les serveurs de jeu.
  - Test de charge au-delà de 20 requêtes/s.
  - Couverture du domaine d'au moins 80 %.
  - Test parallèle pour la déduplication et l'idempotence.

**Composants et données impactés**
- **Nouveau service** (nom à décider) avec son schéma MariaDB. Il consomme `match.finished` depuis `nebula.events`, via `outbox-relay`. Il a besoin de tables pour les saisons, les scores par saison et joueur, et les `match_id` déjà traités.
- **`gateway`** : nouvelles routes `/v2/` et nouvelle portée dans `scopes.yaml`.
- **Redis** : projection `ZSET` du classement, avec TTL et tâche de reconstruction.
- **`profile-svc`** : appelé pour les pseudonymes (800 ms de délai maximal, 2 tentatives, via `gateway`) et émetteur de `profile.deleted`.
- **`match-svc`** : aucune modification a priori. Les événements existants suffisent pour `match_id`, `player_id`, `score` et `finished_at`.
- **Entrepôt analytique** : les événements bruts y sont conservés 24 mois (`data/analytique.md`). Ce n'est pas une source pour une fonctionnalité en jeu.

**Risques de régression**
- Un doublon de `match.finished` fausserait les scores si la déduplication manque.
- Le volume d'écritures (40 parties/s multipliées par le nombre de joueurs par partie) peut dépasser la limite de transaction de 2 s. Il peut aussi provoquer des interblocages sur les lignes de classement.
- Un TTL de 3 600 s sans reconstruction fiable donnerait des classements périmés ou perdus. Redis ne doit pas devenir source de vérité.
- Une portée ou une route mal déclarée peut ouvrir un accès non voulu. La limite de 50 requêtes/s par jeton peut aussi être atteinte.
- Un pseudonyme stocké ou journalisé violerait le RGPD, ainsi qu'une suppression de compte non propagée sous 30 jours.
- Une migration non rétrocompatible casserait la bascule blue/green.
- La charge sur MariaDB et `outbox-relay` (lecture toutes les 500 ms) est à surveiller.

**Plan d'implémentation**
1. Trancher les points ouverts ci-dessous. Si le choix est un nouveau service, rédiger un ADR et faire valider la portée par l'équipe sécurité.
2. Migrations Flyway du schéma, en expand/contract.
3. Consommateur de `match.finished`, avec déduplication sur `match_id` et mise à jour des scores dans une transaction courte, avec verrous par identifiant croissant.
4. Projection Redis `ZSET`, invalidation après commit et tâche de reconstruction.
5. Routes `/v2/` paginées par curseur, portée, `Idempotency-Key` pour les endpoints de modification, et pseudonymes obtenus via `profile-svc`.
6. Gestion de `profile.deleted`.
7. Tests Testcontainers, Pact, charge et concurrence. Métriques, tableau de bord et alerte.
8. Livraison derrière un drapeau `flagd`, un mardi ou un jeudi entre 10 h et 16 h.

**Informations manquantes :** la durée de conservation des classements des saisons terminées n'apparaît dans aucun document. Aucun document ne définit non plus la durée d'une saison, la règle de calcul du classement, le service propriétaire, ni la politique de purge du schéma (`docs/data/schemas/` ne couvre pas ce cas). Je n'ai pas lu les documents de sauvegardes, de profil ni d'inventaire.