# Note de cadrage : échange d'objets (trade) dans inventory-svc

## Contraintes

- **Invariants** (svc-inventory) : 1 seul propriétaire par exemplaire ; `locked = 1` interdit toute cession ; max 500 exemplaires par joueur (un échange 1 contre 1 ne change pas les compteurs, à tester).
- **Anti-triche** (sec-anticheat) : le backend fait autorité (propriété vérifiée en base) ; ligne `economy_audit` (qui, quoi, quand, clé d'idempotence) dans la même transaction, conservée 400 jours ; 20 transferts/joueur/heure, sinon `429` + `TRANSFER_RATE_LIMITED` ; compte de moins de 72 h : ni don ni réception.
- **Architecture** (backend-rules) : accès via `gateway` ; un service, un schéma ; appels inter-services 800 ms max, 2 tentatives ; `Idempotency-Key` obligatoire (24 h, rejeu = réponse d'origine) ; état et événement dans la même transaction.
- **API** (api-conventions, api-auth) : route sous `/v2/`, ressources au pluriel en anglais, `application/problem+json` avec `code` stable, réponse = état résultant ; 50 req/s par jeton ; joueurs dans le chemin/corps, jamais déduits du jeton ; nouvelle portée = `gateway/scopes.yaml` validé par l'équipe sécurité (existantes : `inventory:read`, `inventory:write`).
- **MariaDB** (db-mariadb) : `REPEATABLE READ` ; transaction 2 s max ; `FOR UPDATE` par identifiant croissant ; pas de jointure inter-schémas ; `created_at`/`updated_at` ; migration Flyway `V<année><mois><jour>_<n>__description.sql`, relue par un second développeur.
- **Cache** (cache-redis, svc-inventory) : `inventory:player:{playerId}` (60 s ; TTL max 300 s) ; après commit, `DEL`, pas de réécriture.
- **Événements** (adr-outbox) : `inventory_outbox` ; relais toutes les 500 ms ; au moins une fois (consommateurs idempotents) ; ordre par agrégat seulement ; purge à 7 jours.
- **Livraison** (ops-deploy, adr-flags) : drapeau `flagd` désactivé par défaut, nommé `<service>.<fonctionnalité>` (ex. `inventory.trade`), supprimé 60 jours max après activation complète ; blue/green, migrations expand/contract ; production mardi/jeudi 10 h-16 h ; retour arrière < 5 min.
- **Qualité** (qa-testing, ops-observability) : Testcontainers MariaDB ; Pact ; test de charge si > 20 req/s ; couverture domaine 80 % ; test parallèle des règles de concurrence ; p95 < 250 ms à `gateway` ; métriques préfixées `inventory_` ; alerte erreurs 1 % sur 5 min ; `player_id` seul dans les journaux.

## Composants et données impactés

- `inventory-svc` : nouvelle route ; `item_instances` (`owner_player_id` de 2 lignes) ; `inventory_outbox` ; `economy_audit` (emplacement non documenté).
- Redis : `inventory:player:{A}` et `inventory:player:{B}`.
- `gateway` (routage, portée), serveurs Unreal (contrat Pact), `profile-svc` (âge du compte, via `gateway`).
- Consommateurs de `inventory.item_granted`/`item_removed` (non documentés).

## Risques de régression

- **Cache** : oublier un des 2 joueurs, ou invalider avant commit (« première source de régressions », svc-inventory).
- **Interblocage** : échanges croisés A↔B et B↔A ; verrouiller les 2 `item_instances` par `id` croissant.
- **Concurrence** : même exemplaire dans 2 échanges ; revérifier `locked` et propriété après verrou.
- **Événements** : réutiliser `item_granted`/`item_removed` peut passer pour de vraies attributions chez les consommateurs ; un nouvel événement les impacte ; doublons possibles.
- **Plafond** : un échange vaut-il 1 ou 2 transferts ?
- **Transaction > 2 s** : appel à `profile-svc` hors transaction.
- **RGPD** (data-privacy) : suppression/anonymisation sous 30 jours après `profile.deleted`, mais `economy_audit` conservée 400 jours : conflit non arbitré.
- **Déploiement** : migration non rétrocompatible bloquant le retour arrière.

## Plan d'implémentation

1. Trancher les points ouverts ; créer le drapeau `inventory.trade`.
2. Migration Flyway expand si `economy_audit` doit être créée/étendue.
3. Domaine : validations (propriété, `locked`, 500, âge ≥ 72 h, plafond horaire), verrous par `id` croissant, changement de propriétaires, audit et outbox dans une transaction ≤ 2 s.
4. Route `/v2/` : `Idempotency-Key`, portée, `problem+json`, `DEL` des 2 clés après commit.
5. Tests : Testcontainers, parallèles (même exemplaire, échanges croisés, rejeu), Pact, charge si > 20 req/s.
6. Métriques, tableau de bord, alerte ; mise en production mardi/jeudi derrière le drapeau.

Informations manquantes : schéma et emplacement de `economy_audit` ; source de la date de création du compte (`players` documentée sans `created_at`, absente de `GET /v2/players/{playerId}`) ; décompte du plafond de 20 ; nom et contenu des événements de trade, consommateurs ; portée à utiliser ; trafic attendu ; nom de route et codes d'erreur ; arbitrage RGPD/400 jours ; sort d'un échange avec compte supprimé.
