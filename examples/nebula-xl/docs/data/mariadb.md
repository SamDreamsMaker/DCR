# MariaDB : règles d'utilisation

- Version : MariaDB 10.11, moteur InnoDB.
- Niveau d'isolation : `REPEATABLE READ` (valeur par défaut, à ne pas changer par session).
- Durée maximale d'une transaction : 2 secondes. Au-delà, le superviseur la tue.
- **Ordre de verrouillage** : quand une transaction verrouille plusieurs lignes d'une même table (`SELECT ... FOR UPDATE`), elle les prend par identifiant croissant, afin d'éviter les interblocages.
- Aucune jointure entre schémas, aucune clé étrangère entre schémas.
- Toute table possède les colonnes `created_at` et `updated_at`.
- Les migrations sont écrites avec Flyway, nommées `V<année><mois><jour>_<n>__description.sql`, et relues par un second développeur.
- Les procédures stockées sont interdites pour la logique métier.
- Toute requête exécutée plus de 10 fois par seconde doit être couverte par un index.
