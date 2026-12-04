**Note de cadrage : échange d'objets (trade) dans inventory-svc**

## Contraintes

- **Autorité et audit** (`securite/anti-triche.md`) :
  - Le backend valide tout : aucun propriétaire n'est accepté sans vérification en base.
  - Chaque transfert est inscrit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction. Rétention : 400 jours.
  - Plafond de 20 transferts par joueur et par heure, sinon `429` avec le code `TRANSFER_RATE_LIMITED`.
  - Un compte de moins de 72 h ne peut ni donner ni recevoir.
- **Invariants** (`services/inventaire.md`) :
  - Un seul propriétaire par exemplaire.
  - Un exemplaire avec `locked = 1` est incessible.
  - Maximum 500 exemplaires par joueur, à vérifier pour A et pour B après échange.
- **Atomicité et verrous** (`data/mariadb.md`) :
  - Transaction de 2 s maximum, isolation `REPEATABLE READ` inchangée.
  - Les lignes `item_instances` sont verrouillées (`FOR UPDATE`) par identifiant croissant, pour éviter l'interblocage entre deux trades croisés.
- **Règles backend** (`architecture/regles-backend.md`) :
  - Les serveurs de jeu passent uniquement par `gateway`.
  - Un service ne touche que son schéma.
  - Appels inter-services : 800 ms maximum, 2 tentatives.
  - `Idempotency-Key` obligatoire, conservée 24 h.
  - État et événement dans la même transaction.
- **Événements** (ADR-007, ADR-010) :
  - Écriture dans `inventory_outbox`. Le relais publie toutes les 500 ms. Livraison au moins une fois, donc consommateurs idempotents.
  - Champ `schema_version` obligatoire.
- **API** (`api/conventions.md`, `api/authentification.md`) :
  - Route sous `/v2/`, erreurs en `application/problem+json` avec un `code` stable.
  - La réponse renvoie l'état résultant.
  - Limite de 50 req/s par jeton.
  - Les deux joueurs sont passés explicitement dans la requête, jamais déduits du jeton.
  - Portée requise : seule `inventory:write` existe. Toute nouvelle portée va dans `gateway/scopes.yaml`, avec validation sécurité.
- **Cache** (`data/redis.md`) : TTL de 300 s maximum. Après commit, `DEL` de `inventory:player:{A}` et de `inventory:player:{B}`, sans réécriture.
- **Livraison** (`ops/deploiement.md`, ADR-011) :
  - Drapeau flagd désactivé par défaut, par exemple `inventory.trading`. Il est évalué côté service et supprimé au plus tard 60 jours après activation complète.
  - Migration expand/contract, rétrocompatible.
  - Mises en production le mardi et le jeudi, de 10 h à 16 h.
  - Retour arrière en moins de 5 minutes.
- **Qualité** (`qualite/tests.md`, `ops/observabilite.md`) :
  - Tests Testcontainers MariaDB et tests Pact.
  - Couverture domaine d'au moins 80 %.
  - Test parallèle pour le verrou et l'idempotence.
  - Test de charge si le trafic dépasse 20 req/s.
  - Objectif p95 < 250 ms à `gateway`.
  - Alerte à 1 % d'erreurs sur 5 min.
  - Dans les journaux, `player_id` uniquement.

## Composants et données impactés

- `inventory-svc` : nouvelle route `/v2/` de trade, et mise à jour de `item_instances.owner_player_id`.
- Table `economy_audit` : la documentation ne dit pas à quel schéma elle appartient.
- `inventory_outbox` : nouveaux événements.
- `gateway` : routage, portée, limite de débit.
- Redis : deux clés invalidées.
- `profile-svc` : source probable de l'ancienneté du compte (voir informations manquantes).
- Tests Pact côté serveurs de jeu.
- Tableau de bord et alerte.

## Risques de régression

- **Cache d'inventaire** : c'est la première source de régressions (`inventaire.md`). Oublier le `DEL` de l'un des deux joueurs laisse une lecture périmée jusqu'à 60 s.
- **Interblocage** si l'ordre de verrouillage par identifiant croissant n'est pas respecté.
- **Dépassement de 2 s** de transaction, si l'appel à `profile-svc` est fait à l'intérieur.
- **Doublons d'événements** (au moins une fois) chez les consommateurs.
- **Contournement de `locked`** ou du plafond de 500 exemplaires.
- **Rejeu** sans `Idempotency-Key` : double échange.
- **Compteur d'une heure** : sa fenêtre de comptage n'est pas définie (voir ci-dessous).
- **Blue/green** : deux versions coexistent, donc la migration doit rester rétrocompatible.

## Plan d'implémentation

1. Trancher les points manquants (portée, événements, ancienneté du compte, compteur).
2. Migration Flyway en expand, rétrocompatible, si nécessaire.
3. Domaine : validation (propriétaires, `locked`, 500 exemplaires, 72 h, plafond), verrous triés, échange, `economy_audit` et outbox dans une même transaction.
4. Route `/v2/` idempotente, erreurs `problem+json`, derrière le drapeau flagd.
5. Invalidation Redis des deux clés après commit.
6. Tests (Testcontainers, Pact, concurrence parallèle, charge si nécessaire), métriques `inventory_*`, tableau de bord et alerte.
7. Mise en production un mardi ou un jeudi entre 10 h et 16 h, drapeau activé progressivement.

**Informations manquantes :**
- Nom de la nouvelle route et de la portée (`inventory:trade` ou `inventory:write`).
- Noms et schémas des événements de trade (`inventory.item_removed` et `inventory.item_granted` sont-ils réutilisables ?).
- Source et accès à la date de création du compte : `profile.players` n'a pas de colonne `created_at` documentée, et `profile-svc` n'expose aucune API pour la lire.
- Schéma propriétaire de `economy_audit`.
- Fenêtre de comptage des 20 transferts par heure (glissante ou fixe, un trade compte-t-il pour 1 ou 2 par joueur), et lieu de stockage du compteur.
- Trafic attendu, qui décide du test de charge.
- Consentement de B, expiration et annulation d'une demande : non spécifiés.