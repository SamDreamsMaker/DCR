**Note de cadrage : classement saisonnier (leaderboard)**

Aucun document ne traite du leaderboard ni des saisons. Seul `data/redis.md` mentionne les classements. Le reste ci-dessous est déduit des règles générales.

**Contraintes**
- **Source des résultats** : l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste `player_id`/`score`). C'est « la seule source autorisée » pour les autres services (`services/matchmaking.md`). Pas de lecture du schéma `match`, car « un service, un schéma » (`architecture/regles-backend.md`, règle 2).
- **Livraison au moins une fois** : il faut dédupliquer sur `match_id` (`matchmaking.md`, `adr-007-outbox.md`). L'ordre n'est garanti que par agrégat.
- **Volumétrie** : environ 40 parties terminées par seconde en pointe (`matchmaking.md`).
- **Stockage durable** : MariaDB 10.11, dans un schéma propre au nouveau service. Pas de jointure ni de clé étrangère entre schémas. Transaction de 2 s maximum. Colonnes `created_at` et `updated_at` obligatoires. Migrations Flyway `V<année><mois><jour>_<n>__description.sql` relues par un second développeur. Pas de procédure stockée. Index obligatoire sur toute requête de plus de 10 par seconde (`data/mariadb.md`).
- **Redis** : cache seulement, jamais source de vérité. Un `ZSET` de classement peut avoir un TTL de 3 600 s au maximum (au lieu de 300 s), à condition qu'une tâche de reconstruction depuis MariaDB existe. Clés au format `{service}:{entité}:{identifiant}`, valeur de 64 Ko maximum, pas de `MULTI`/`WATCH` (`data/redis.md`). Invalidation par `DEL` après commit.
- **Accès des serveurs de jeu** : uniquement via `gateway`, jamais directement à MariaDB ou Redis (règle 1). Authentification par mTLS puis JWT de 15 min. Il faut une nouvelle portée, par exemple en lecture seule, ajoutée à `gateway/scopes.yaml` et validée par la sécurité. Les portées existantes sont `match:read` et `match:write`, entre autres (`api/authentification.md`).
- **API** : routes sous `/v2/` (`/v1/` est gelé), ressources au pluriel en anglais, pagination par curseur de 100 éléments au maximum, erreurs `application/problem+json`. Limite de 50 requêtes/s par jeton de serveur de jeu (`api/conventions.md`).
- **Données personnelles** : ne stocker que `player_id`. Le pseudonyme se demande à `profile-svc` à l'affichage. Les données d'un joueur supprimé (événement `profile.deleted`) doivent être supprimées ou anonymisées sous 30 jours (`data/donnees-personnelles.md`).
- **Événements et idempotence** : tout événement émis passe par l'outbox dans la même transaction (ADR-007). Tout endpoint modifiant l'état exige `Idempotency-Key`, conservée 24 h.

**Composants et données impactés**
- **Nouveau service** de classement, avec son schéma MariaDB, sa table `*_outbox` et un consommateur de `nebula.events`.
- **`match-svc`** : aucun changement attendu, il publie déjà `match.finished`.
- **`gateway`** : nouvelles routes `/v2/` et nouvelle portée dans `scopes.yaml`.
- **`profile-svc`** : appelé pour les pseudonymes, avec un délai de 800 ms et 2 tentatives au maximum (règle 3). Il émet `profile.deleted`.
- **Redis** : projection `ZSET`.
- **Serveurs Unreal** : nouveau client de lecture.
- **Sauvegardes** : sauvegarde MariaDB nocturne à 02 h 00, conservée 35 jours (`ops/sauvegardes.md`).

**Risques de régression**
- La charge d'écriture (40 parties/s, plusieurs joueurs par partie) peut dépasser le budget de 2 s par transaction. Il faut prévoir des mises à jour par lot et un verrouillage par identifiant croissant (`mariadb.md`).
- Un rejeu de `match.finished` fausserait les scores si la déduplication manque.
- Un TTL de Redis supérieur à 3 600 s ou l'absence de tâche de reconstruction violerait `redis.md`.
- Le quota de 50 requêtes/s par jeton peut être atteint si les serveurs de jeu interrogent le classement en continu.
- Une lecture directe du schéma `match` demanderait un ADR de dérogation.
- Un pseudonyme stocké dans le classement serait non conforme au RGPD.

**Plan d'implémentation**
1. Valider la portée, le nom du service et la durée de conservation avec l'équipe produit et la sécurité.
2. Créer le schéma et les migrations Flyway : scores par saison et par joueur, table de déduplication par `match_id`, outbox.
3. Consommer `match.finished` de façon idempotente et agréger par saison.
4. Mettre en place la projection `ZSET` avec une tâche de reconstruction.
5. Exposer les routes `/v2/` en lecture via `gateway`, paginées par curseur.
6. Gérer `profile.deleted` et la purge nocturne.
7. Ajouter les tests de charge à 40 parties/s et de rejeu des événements.

**Informations manquantes** : la durée de conservation des classements des saisons terminées n'est définie dans aucun document. Les seules durées voisines (outbox 7 jours, sauvegardes 35 jours, entrepôt analytique 24 mois dans `data/analytique.md`) ne s'appliquent pas à cette donnée. Sont également absents : la définition d'une saison (durée, calendrier, bascule), la formule de calcul du classement, le nom et le propriétaire du service, la portée à créer, et la prise en compte des modes de jeu (`mode`).