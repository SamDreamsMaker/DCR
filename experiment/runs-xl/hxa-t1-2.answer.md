**Note de cadrage : échange d'objets (trade) dans `inventory-svc`**

## Contraintes

- **Passage par `gateway`** : le serveur de jeu ne touche jamais MariaDB ni Redis (`architecture/regles-backend.md`, règle 1).
- **Un seul schéma** : `inventory-svc` est seul propriétaire de son schéma. Il ne lit pas le schéma `profile` pour vérifier l'âge d'un compte. Il doit passer par l'API ou les événements, avec un délai maximal de 800 ms et 2 tentatives au plus (règles 2 et 3).
- **Idempotence** : l'en-tête `Idempotency-Key` est obligatoire. Clé et réponse sont conservées 24 h (règle 4).
- **Pas de double écriture** : le changement d'état et l'événement sont écrits dans la même transaction, via `inventory_outbox` (règle 5 ; `adr/adr-007-outbox.md`). `outbox-relay` lit toutes les 500 ms. La livraison est « au moins une fois », donc les consommateurs doivent être idempotents. L'ordre n'est garanti que pour un même agrégat.
- **Invariants d'inventaire** (`services/inventaire.md`) :
  - un exemplaire a exactement un propriétaire ;
  - un exemplaire `locked = 1` ne peut être ni vendu ni cédé ;
  - un joueur possède au plus 500 exemplaires.
- **MariaDB** (`data/mariadb.md`) :
  - transaction de 2 s maximum, au-delà elle est tuée ;
  - isolation `REPEATABLE READ`, à ne pas changer ;
  - verrous `SELECT ... FOR UPDATE` pris par identifiant croissant ;
  - migration Flyway `V<année><mois><jour>_<n>__description.sql`, relue par un second développeur ;
  - colonnes `created_at` et `updated_at` sur toute table ;
  - procédures stockées interdites.
- **Anti-triche** (`securite/anti-triche.md`) :
  - le backend fait autorité et vérifie les propriétaires en base ;
  - chaque transfert est inscrit dans `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction ;
  - ces lignes sont conservées 400 jours ;
  - plafond de 20 transferts par joueur et par heure, sinon `429` avec le code `TRANSFER_RATE_LIMITED` ;
  - un compte de moins de 72 h ne peut ni donner ni recevoir.
- **API** (`api/conventions.md`) :
  - route sous `/v2/`, ressources au pluriel et en anglais ;
  - erreurs en `application/problem+json` avec un `code` stable ;
  - identifiants opaques ;
  - la réponse renvoie l'état résultant ;
  - limite de 50 requêtes/s par jeton de serveur de jeu.
- **Authentification** (`api/authentification.md`) :
  - les portées existantes sont `inventory:read` et `inventory:write` ;
  - toute nouvelle portée va dans `gateway/scopes.yaml`, avec validation de l'équipe sécurité ;
  - les joueurs A et B doivent figurer explicitement dans le chemin ou le corps, jamais déduits du jeton.
- **Redis** (`data/redis.md`) : la clé `inventory:player:{playerId}` (cache de 60 s) est invalidée par `DEL` après le commit, pour chacun des deux joueurs. Elle n'est pas réécrite.
- **Drapeau** : `inventory.trade`, évalué côté service, supprimé au plus 60 jours après activation complète (`adr/adr-011-flagd.md`).
- **Tests** (`qualite/tests.md`) :
  - Testcontainers MariaDB ;
  - tests de contrat Pact ;
  - couverture domaine d'au moins 80 % ;
  - test parallèle pour les verrous et l'idempotence ;
  - test de charge si le trafic dépasse 20 requêtes/s.

## Composants et données impactés

- `gateway` : nouvelle route et éventuelle portée.
- `inventory-svc` : endpoint de trade, logique de validation, appel à `profile-svc` pour l'ancienneté des comptes.
- Tables `item_instances` (changement de `owner_player_id`), `inventory_outbox` et `economy_audit`. Le schéma d'`economy_audit` n'est pas documenté.
- Redis : deux clés `inventory:player:{playerId}`.
- Événements : `inventory.item_granted` et `inventory.item_removed` sont les seuls existants. Les consommateurs actuels sont inconnus.
- Serveurs de jeu : nouveau contrat Pact.

## Risques de régression

- **Cache** : c'est la première source de régressions selon `services/inventaire.md`. Il faut invalider les deux joueurs.
- **Interblocage** : deux trades croisés (A↔B et B↔A) peuvent se bloquer si les verrous ne sont pas pris par identifiant croissant des deux `item_instances`.
- **Plafond de 500** : l'échange 1 contre 1 laisse les deux comptes à 500 inchangés. Il faut tout de même valider le plafond côté serveur si le trade évolue.
- **Atomicité** : l'échange doit être indivisible, avec les deux changements de propriétaire, l'audit et l'outbox dans une seule transaction de 2 s maximum.
- **Événements** : le choix de réutiliser `item_granted` et `item_removed` ou d'en créer de nouveaux peut casser les consommateurs. Un trade ne doit pas produire un état intermédiaire visible.
- **Quota** : on ne sait pas si un trade compte pour un ou deux transferts (voir plus bas), ce qui peut bloquer des joueurs à tort.
- **Rejeu** : un rejeu d'`Idempotency-Key` doit renvoyer la réponse d'origine.

## Plan d'implémentation

1. Trancher les points ouverts : portée, événements, décompte du quota, vérification d'ancienneté.
2. Migration Flyway (si `economy_audit` doit évoluer) et relecture par un second développeur.
3. Endpoint `/v2/…` sous le drapeau `inventory.trade`.
4. Transaction unique, sous 2 s : verrouillage par identifiant croissant, contrôle de `locked`, des propriétaires et du plafond, puis changement des propriétaires, `economy_audit` et `inventory_outbox`.
5. `DEL` des deux clés de cache après commit.
6. Portée dans `gateway/scopes.yaml` et validation par la sécurité.
7. Tests : intégration, Pact, concurrence parallèle (trades croisés, rejeu), charge si nécessaire.
8. Activation progressive, puis suppression du drapeau sous 60 jours.

**Informations manquantes :**
- La portée à utiliser (`inventory:write` ou une nouvelle portée) et la route exacte du trade.
- Le décompte du plafond de 20 transferts/h pour un trade (un ou deux transferts, pour A, pour B ou pour les deux).
- Le moyen de connaître l'ancienneté d'un compte : aucune API de `profile-svc` n'est documentée.
- Le schéma d'`economy_audit` et le schéma d'événement d'un trade.
- Les consommateurs des événements d'inventaire.
- Les règles d'équivalence de valeur ou de consentement des deux joueurs.
- Le trafic attendu.