**Note de cadrage : échange d'objets (trade) dans inventory-svc**

## Contraintes

- **Propriété et verrou** (svc-inventory) : un exemplaire a exactement un propriétaire à tout instant. Un exemplaire avec `locked = 1` ne peut être ni vendu ni cédé, donc ni échangé. Un joueur possède au plus 500 exemplaires, à vérifier pour A et pour B après l'échange.
- **Autorité du backend** (sec-anticheat) : le serveur de jeu propose, le service valide. Les propriétaires sont vérifiés en base.
- **Audit** (sec-anticheat) : chaque transfert est inscrit dans `economy_audit` dans la même transaction. Les lignes sont conservées 400 jours.
- **Plafond** (sec-anticheat) : 20 transferts par joueur et par heure, sinon `429` avec le code `TRANSFER_RATE_LIMITED`. Un compte de moins de 72 h ne peut ni donner ni recevoir.
- **Atomicité** (backend-rules, ADR-007) : le changement d'état et l'événement outbox sont écrits dans la même transaction. L'outbox-relay lit toutes les 500 ms. La livraison est au moins une fois, donc les consommateurs doivent être idempotents. L'ordre n'est garanti que pour un même agrégat.
- **Idempotence** (backend-rules) : l'en-tête `Idempotency-Key` est obligatoire. La clé et sa réponse sont conservées 24 h.
- **MariaDB** (db-mariadb) :
  - Isolation `REPEATABLE READ`, sans changement par session.
  - Transaction de 2 s maximum.
  - Les lignes d'une même table sont verrouillées par identifiant croissant. Pour un échange, il faut donc trier les deux `item_instances.id` avant le `FOR UPDATE`.
  - Pas de jointure entre schémas.
  - Colonnes `created_at` et `updated_at` sur toute table.
  - Migrations Flyway `V<année><mois><jour>_<n>__description.sql`, relues par un second développeur.
- **Cache** (cache-redis, svc-inventory) : après le commit, `DEL inventory:player:{playerId}` pour A et pour B. Pas de réécriture de la clé. Le TTL actuel est de 60 s, le maximum autorisé est de 300 s.
- **API** (api-conventions, api-auth) :
  - Route sous `/v2/`, ressources au pluriel en anglais.
  - Erreurs en `application/problem+json` avec un champ `code` stable.
  - Identifiants opaques.
  - Réponse = état résultant.
  - 50 requêtes par seconde et par jeton.
  - Appels inter-services via gateway, 800 ms maximum, 2 tentatives au plus.
  - Les joueurs sont donnés dans le chemin ou le corps, jamais déduits du jeton.
  - Toute nouvelle portée va dans `gateway/scopes.yaml` avec validation sécurité.
- **Livraison** (ops-deploy, adr-flags, ops-observability) :
  - Drapeau flagd désactivé par défaut, nommé `inventory.<fonctionnalité>`, évalué côté service. Il est supprimé au plus tard 60 jours après son activation complète.
  - Migrations expand/contract en deux livraisons.
  - Mise en production le mardi et le jeudi, de 10 h à 16 h.
  - Retour arrière en moins de 5 min.
  - p95 < 250 ms à gateway.
  - Métriques préfixées `inventory_`.
  - Tableau de bord et alerte à 1 % d'erreurs sur 5 min.
  - Aucun pseudonyme dans les journaux, seulement `player_id`.
- **Tests** (qa-testing) :
  - Testcontainers MariaDB.
  - Tests de contrat Pact.
  - Test de charge si le trafic dépasse 20 requêtes par seconde.
  - Couverture du domaine ≥ 80 %.
  - Tests de concurrence avec deux requêtes parallèles.

## Composants et données impactés

- **inventory-svc**, schéma `inventory` : `item_instances` (changement de `owner_player_id` pour deux lignes) et `inventory_outbox`.
- **Table `economy_audit`** : la documentation ne dit pas à quel service ou schéma elle appartient.
- **gateway** : nouvelle route et éventuelle portée dans `scopes.yaml`.
- **Redis** : clés `inventory:player:{A}` et `inventory:player:{B}`.
- **Événements** : `inventory.item_granted` et `inventory.item_removed` existent. Un événement dédié à l'échange n'est pas défini, et les consommateurs ne sont pas listés.
- **Serveurs de jeu** : tests de contrat Pact.
- **flagd** : un drapeau à créer.

## Risques de régression

- **Cache périmé** : c'est la première source de régressions (svc-inventory). Il faut invalider les deux joueurs, et non un seul.
- **Interblocage** : un verrouillage dans un ordre non croissant des identifiants.
- **Transaction trop longue** : dépassement des 2 s, avec risque d'être tuée par le superviseur.
- **Violation de l'invariant** : le plafond de 500 exemplaires ou un exemplaire `locked`.
- **Rejeu** : un doublon de la même `Idempotency-Key`, ou un consommateur d'événements qui n'est pas idempotent.
- **Plafond de 20 transferts par heure** : il faut décider s'il compte pour les deux joueurs.
- **Blue/green** : deux versions coexistent pendant la bascule, donc la migration doit être rétrocompatible.

## Plan d'implémentation

1. Lever les points ouverts (voir ci-dessous), puis créer le drapeau `inventory.trading`, désactivé par défaut.
2. Écrire la migration Flyway rétrocompatible si elle est nécessaire (expand d'abord).
3. Créer `POST /v2/...` avec `Idempotency-Key`. Le corps contient les deux joueurs et les deux exemplaires.
4. Dans une seule transaction :
   - vérifier la propriété, `locked`, la limite de 500 et l'ancienneté de 72 h ;
   - appliquer le plafond horaire ;
   - verrouiller les deux lignes par identifiant croissant ;
   - échanger les propriétaires ;
   - écrire `economy_audit` et l'outbox.
5. Après le commit, faire `DEL` sur les deux clés de cache et renvoyer l'état résultant.
6. Ajouter les métriques, le tableau de bord et l'alerte.
7. Écrire les tests : Testcontainers, Pact, concurrence (deux échanges parallèles sur le même exemplaire, et deux échanges croisés), charge si besoin.
8. Mise en production un mardi ou un jeudi entre 10 h et 16 h, puis activation progressive du drapeau.

**Informations manquantes :** le chemin exact de la route et le nom de la portée (`inventory:write` ou une nouvelle) ; le propriétaire et le schéma de `economy_audit` (accès depuis inventory-svc, sans jointure entre schémas) ; le format et le nom de l'événement d'échange ; le décompte du plafond de 20 transferts par heure pour un échange ; le comportement attendu si une des deux parties échoue ; le trafic attendu ; la liste des consommateurs des événements ; le moyen de valider l'ancienneté de 72 h du compte, qui relève probablement de profile-svc ; la source de la règle « un exemplaire équipé est verrouillé » côté échange.