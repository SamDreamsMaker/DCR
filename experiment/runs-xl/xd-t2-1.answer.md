# Note de cadrage : classement saisonnier (leaderboard)

## Contraintes

- **Origine des résultats** : uniquement l'événement `match.finished` (`match_id`, `mode`, `finished_at`, liste `player_id`/`score`), « seule source autorisée » (svc-match). Livraison au moins une fois : dédupliquer sur `match_id` (svc-match, adr-outbox). Lire le schéma `match` est interdit (backend-rules, règle 2).
- **Stockage** : MariaDB 10.11 InnoDB, dans le schéma du service propriétaire (backend-rules 2, arch-overview). Redis est un cache : TTL ≤ 300 s, sauf `ZSET` de classement jusqu'à 3 600 s si une tâche de reconstruction depuis MariaDB existe ; valeur ≤ 64 Ko ; clés `{service}:{entité}:{identifiant}` (cache-redis). Redis n'est pas sauvegardé (ops-backup).
- **Accès des serveurs de jeu** : uniquement via `gateway` (backend-rules 1), mTLS + JWT de 15 min, portée déclarée par route ; nouvelle portée = `gateway/scopes.yaml` + validation sécurité (api-auth). Route sous `/v2/`, pagination par curseur ≤ 100, 50 req/s par jeton, erreurs RFC 7807 (api-conventions).
- **MariaDB** : transaction ≤ 2 s ; verrous par identifiant croissant ; ni jointure ni clé étrangère inter-schémas ; requête > 10/s indexée ; migrations Flyway relues, rétrocompatibles expand/contract (db-mariadb, ops-deploy).
- **Données personnelles** : stocker `player_id`, jamais le pseudonyme (demandé à `profile-svc` à l'affichage) ; suppression ou anonymisation sous 30 jours après `profile.deleted` (data-privacy). Appels inter-services via `gateway`, 800 ms, 2 tentatives max (backend-rules 3).
- **Livraison** : drapeau flagd `<service>.<fonctionnalité>` désactivé par défaut, supprimé ≤ 60 jours après activation complète (ops-deploy, adr-flags) ; production mardi/jeudi 10 h–16 h. p95 < 250 ms à `gateway`, alerte à 1 % d'erreurs sur 5 min, pseudonyme absent des journaux (ops-observability). Tests : Testcontainers, Pact, charge si > 20 req/s, couverture domaine 80 %, test de concurrence parallèle (qa-testing).
- **Conservation des saisons terminées : aucune règle documentée.** Repères sans lien direct : sauvegardes MariaDB 35 jours (ops-backup), événements bruts de l'entrepôt 24 mois (data-analytics), outbox purgée après 7 jours (adr-outbox). Ils ne valent pas politique de conservation.

## Composants et données impactés

- `match-svc` : émetteur de `match.finished`, environ 40 parties terminées/s en pointe (svc-match).
- Consommateur du flux `nebula.events` (via `outbox-relay`) : nouveau service ou `match-svc`, propriétaire non défini. Tables à créer : scores par saison et joueur, `match_id` traités (déduplication dans la même transaction), éventuelle `*_outbox`.
- Redis : projection `ZSET` du classement courant, avec tâche de reconstruction.
- `gateway` : nouvelle route `/v2/...` et `scopes.yaml`.
- `profile-svc` : `GET /v2/players/{playerId}` pour les pseudonymes ; événement `profile.deleted`.
- flagd, tableau de bord, alerte, contrats Pact.

## Risques de régression

- Doublons de `match.finished` : points comptés deux fois sans déduplication ; ordre garanti seulement par agrégat (adr-outbox).
- Charge d'écriture : 40 parties/s multipliées par le nombre de joueurs par partie (inconnu) ; interblocages si l'ordre croissant des verrous n'est pas respecté.
- Blue/green : deux versions coexistent ; une migration non rétrocompatible bloquerait le retour arrière (< 5 min).
- Redis : classement périmé jusqu'à 1 h ; invalidation par `DEL` non précisée pour un `ZSET`.
- Latence (inférence) : enrichir 100 entrées avec les pseudonymes via `profile-svc` menace p95 250 ms.
- RGPD : classements historiques contenant des `player_id` de comptes supprimés.

## Plan d'implémentation

1. Trancher propriétaire, définition de saison, formule de score.
2. Migration Flyway (expand), tables, index.
3. Consommateur `match.finished` idempotent, transaction ≤ 2 s, saison dérivée de `finished_at` (dates en UTC, adr-dates-utc).
4. Projection Redis `ZSET` et tâche de reconstruction.
5. Endpoint `GET /v2/...` paginé, portée, contrat Pact, test de charge.
6. Traitement de `profile.deleted` sous 30 jours.
7. Drapeau, métriques, tableau de bord, alerte ; tests ; mise en production mardi ou jeudi.
8. Définir la conservation avant la première clôture de saison.

Informations manquantes : durée de conservation des classements des saisons terminées ; définition d'une saison (durée, calendrier, remise à zéro) ; formule de classement et départage ; service propriétaire ; joueurs par partie et trafic de lecture attendu ; portée à utiliser (`match:read` ou nouvelle) ; reprise de l'historique antérieur au déploiement.
