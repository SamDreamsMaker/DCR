# Exigences de test

- Tests d'intégration contre une vraie base MariaDB lancée par Testcontainers ; les bases simulées en mémoire sont interdites.
- Tests de contrat Pact pour tout endpoint consommé par les serveurs de jeu.
- Test de charge obligatoire pour tout endpoint dont le trafic attendu dépasse 20 requêtes par seconde.
- Couverture minimale de 80 % sur la couche domaine.
- Toute règle de concurrence (verrou, idempotence) est couverte par un test qui exécute les deux requêtes en parallèle.
