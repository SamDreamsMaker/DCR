# Note de cadrage : classement saisonnier (leaderboard)

**Réponses directes.** Résultats : événement `match.finished` de `match-svc`. Stockage : MariaDB (source de vérité) avec projection Redis (ZSET). Conservation des saisons terminées : **non documentée**.

## Contraintes

- **Source des résultats** : `match.finished` (`match_id`, `mode`, `finished_at`, résultats `player_id`/`score`) est « la seule source autorisée » pour les autres services (services/matchmaking.md). Aucune lecture du schéma `match` : « un service, un schéma » (architecture/regles-backend.md, règle 2) ; aucune jointure entre schémas (data/mariadb.md).
- **Livraison au moins une fois** : dédupliquer sur `match_id` (matchmaking.md). Ordre garanti seulement pour un même agrégat (adr/adr-007-outbox.md).
- **Stockage** : MariaDB 10.11, schéma propre au service. Redis uniquement cache, jamais source de vérité (data/redis.md ; règle 6). Exception : un ZSET de classement peut avoir un TTL jusqu'à 3 600 s (sinon 300 s max) si une tâche de reconstruction depuis MariaDB existe ; valeur max 64 Ko ; `DEL` après commit ; clé `{service}:{entité}:{identifiant}`.
- **MariaDB** : transaction max 2 s ; verrous par identifiant croissant ; index pour toute requête > 10/s ; Flyway ; `created_at`/`updated_at` ; pas de procédure stockée (data/mariadb.md).
- **Accès des serveurs de jeu** : uniquement via `gateway` (règle 1) ; nouvelle portée dans `gateway/scopes.yaml`, validée par la sécurité (api/authentification.md) ; routes sous `/v2/`, pagination par curseur, 100 éléments max, 50 req/s par jeton puis `429` (api/conventions.md).
- **Qualité** : p95 < 250 ms à `gateway`, alerte à 1 % d'erreurs sur 5 min (ops/observabilite.md) ; test de charge au-delà de 20 req/s, Pact, Testcontainers, 80 % de couverture, tests de concurrence parallèles (qualite/tests.md).
- **RGPD** : stocker `player_id`, pas le pseudonyme (demandé à `profile-svc` à l'affichage) ; suppression ou anonymisation sous 30 jours après `profile.deleted` (data/donnees-personnelles.md).
- **Livraison** : drapeau `flagd` désactivé par défaut, migrations expand/contract, production mardi et jeudi 10 h–16 h (ops/deploiement.md ; adr/adr-011-flagd.md).
- **Volumétrie** : environ 40 parties terminées par seconde en pointe (matchmaking.md).
- **Conservation des saisons terminées** : aucune durée documentée. Valeurs voisines à ne pas transposer : sauvegardes 35 jours (ops/sauvegardes.md), entrepôt 24 mois (data/analytique.md), `economy_audit` 400 jours (securite/anti-triche.md).

## Composants et données impactés

- `match-svc` : a priori inchangé. Attention : `match.finished` ne contient pas `rank` (présent dans `match_results`).
- Consommateur du classement (service nouveau ou existant : non précisé) : tables par joueur, saison et mode, plus registre des `match_id` traités ; table `*_outbox` s'il publie des événements (ADR-007).
- Redis : ZSET de projection et tâche de reconstruction.
- `gateway` : routes `/v2/`, `scopes.yaml`, contrat OpenAPI 3.1 (adr/adr-003-rest.md).
- `profile-svc` : pseudonymes (délai 800 ms, 2 tentatives, règle 3) et événement `profile.deleted`.
- Serveurs Unreal : nouveaux appels, tests de contrat Pact.

## Risques de régression

- Double comptage ou ordre inversé des événements si le traitement n'est pas idempotent.
- Pointe de 40 parties/s : écritures concurrentes, transaction > 2 s tuée, interblocage si verrous non ordonnés.
- Redis : `DEL` à chaque commit à cette cadence annule l'intérêt du cache ; classement trop gros pour 64 Ko ; Redis n'est pas sauvegardé (ops/sauvegardes.md), donc la reconstruction est vitale.
- Quota de 50 req/s par jeton partagé avec les autres appels des serveurs de jeu.
- Migration non rétrocompatible : bloque le retour arrière en moins de 5 minutes (ops/deploiement.md).
- Joueurs supprimés encore présents dans les classements ; pseudonyme écrit dans les journaux (interdit).

## Plan d'implémentation

1. Lever les questions ouvertes (saison, conservation, propriétaire du service) ; ADR si dérogation.
2. Migration Flyway « expand » (tables, index), drapeau `flagd` désactivé.
3. Consommateur `match.finished` idempotent (déduplication `match_id`, dates UTC, adr/adr-004-dates-utc.md).
4. ZSET de projection et tâche de reconstruction depuis MariaDB.
5. Endpoint de lecture `/v2/` paginé, nouvelle portée validée, pseudonymes via `profile-svc`.
6. Traitement de `profile.deleted` sous 30 jours.
7. Tests (Testcontainers, Pact, concurrence, charge), métriques, tableau de bord, alerte.
8. Activation progressive du drapeau, mardi ou jeudi.

Informations manquantes : durée de conservation des classements des saisons terminées ; définition d'une saison (durée, bornes, clôture, événements tardifs) ; formule de classement, départage, périmètre par mode ou global ; service propriétaire ; fraîcheur acceptable du classement ; trafic de consultation attendu ; durée de rétention de `nebula.events` pour un rattrapage.
