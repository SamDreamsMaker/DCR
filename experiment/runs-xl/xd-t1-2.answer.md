# Note de cadrage : échange d'objets (trade) dans inventory-svc

## Contraintes

- **Accès** : serveurs de jeu uniquement via `gateway`, jamais MariaDB/Redis ; appels inter-services 800 ms max, 2 tentatives (backend-rules).
- **API** (api-conventions, api-auth) : route sous `/v2/`, ressource au pluriel en anglais, erreurs `application/problem+json` avec `code` stable, réponse = état résultant ; 50 req/s par jeton de serveur de jeu, sinon 429. Joueurs A et B dans le chemin ou le corps, jamais déduits du jeton ; toute nouvelle portée va dans `gateway/scopes.yaml`, validée par la sécurité.
- **Idempotence** (backend-rules) : `Idempotency-Key` obligatoire, conservée 24 h, rejeu = réponse d'origine.
- **Invariants** (svc-inventory) : un seul propriétaire à tout instant ; `locked = 1` ni vendu ni cédé ; 500 exemplaires max par joueur.
- **Anti-triche** (sec-anticheat) : propriétaires vérifiés en base ; ligne `economy_audit` (qui, quoi, quand, clé d'idempotence) dans la même transaction, conservée 400 jours ; 20 transferts par joueur et par heure, sinon 429 `TRANSFER_RATE_LIMITED` ; compte de moins de 72 h ni donneur ni receveur.
- **MariaDB** (db-mariadb) : REPEATABLE READ ; transaction 2 s max ; `FOR UPDATE` par identifiant croissant ; pas de jointure ni clé étrangère inter-schémas ; `created_at`/`updated_at` ; migrations Flyway relues par un second développeur.
- **Événements** (adr-outbox, adr-schema-evenements) : écrits dans `inventory_outbox` dans la même transaction ; au moins une fois, ordre par agrégat seulement, relais toutes les 500 ms, purge à 7 jours ; champ `schema_version`.
- **Cache** (cache-redis, svc-inventory) : après commit, `DEL` de `inventory:player:{playerId}` pour chaque joueur touché ; jamais de réécriture ; TTL actuel 60 s (max 300 s).
- **Livraison** (ops-deploy, adr-flags) : drapeau flagd `inventory.<fonctionnalité>`, désactivé par défaut, retiré 60 jours max après activation complète ; migrations expand/contract en deux livraisons ; mise en production mardi/jeudi 10 h–16 h ; retour arrière < 5 min.
- **Observabilité** (ops-observability) : p95 < 250 ms au `gateway` ; métriques préfixées `inventory_` ; `player_id` seul dans les journaux ; tableau de bord et alerte erreurs (1 % sur 5 min).
- **Tests** (qa-testing) : Testcontainers MariaDB, Pact, charge si > 20 req/s, couverture domaine ≥ 80 %, test de concurrence à deux requêtes parallèles.

## Composants et données impactés

`inventory-svc` (nouvelle route, domaine) ; tables `item_instances` (`owner_player_id` des deux lignes, `locked`) et `inventory_outbox` ; `economy_audit` (emplacement non documenté) ; `gateway` (route, `scopes.yaml`) ; `outbox-relay` / flux `nebula.events` ; deux clés Redis `inventory:player:{playerId}` ; flagd ; contrat Pact avec les serveurs Unreal ; `profile-svc` pour l'âge du compte (voir manques).

## Risques de régression

- **Cache** : « première source de régressions » (svc-inventory) ; oublier l'un des deux joueurs, ou un `DEL` échoué après commit, donne une lecture périmée jusqu'à 60 s.
- **Interblocage / durée** : verrouillage hors ordre croissant ; transaction > 2 s tuée. Faire l'éventuel appel à `profile-svc` (jusqu'à 2 × 800 ms) avant la transaction (déduction, non documentée).
- **Blue/green** : deux versions coexistent ; migration non rétrocompatible interdite.
- **Invariants** : exemplaire verrouillé échangé, double propriétaire, rejeu non idempotent, plafond de 500.
- **Consommateurs d'événements** : livraison au moins une fois, donc doublons possibles.

## Plan d'implémentation

1. Lever les points ouverts ci-dessous ; ADR si dérogation.
2. Livraison 1 : migration Flyway additive (`economy_audit` si besoin, index), code derrière le drapeau `inventory.trading`.
3. Domaine : valider propriétaires, `locked`, âge des comptes, plafond 20/h, limite de 500 ; une transaction : verrous par identifiant croissant, échange des `owner_player_id`, audit, outbox ; gestion de `Idempotency-Key`.
4. Après commit : `DEL` des deux clés de cache.
5. Route `/v2/`, portée, tests Pact, métriques, tableau de bord, alerte.
6. Tests d'intégration, de concurrence et de charge ; déploiement mardi/jeudi ; activation progressive ; retrait du drapeau sous 60 jours.

Informations manquantes : route et charge utile ; portée (nouvelle ou `inventory:write`) ; décompte des 20 transferts (un échange = 1 ou 2 ?) ; source de l'âge du compte (`players` n'a pas de date de création, `GET /v2/players/{playerId}` ne renvoie que pseudonyme et région) ; schéma propriétaire de `economy_audit` (absent des tables d'inventory-svc) ; nom, charge utile et consommateurs de l'événement d'échange ; trafic attendu ; consentement des deux joueurs ; cas A = B ; effet de `profile.deleted`.
