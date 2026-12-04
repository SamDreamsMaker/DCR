# Chaîne analytique

- Un export quotidien, lancé à 04 h 00, copie les événements du flux `nebula.events` vers l'entrepôt de données.
- L'entrepôt conserve les événements bruts 24 mois, puis ne garde que des agrégats mensuels.
- Les tableaux de bord produit sont rafraîchis une fois par jour ; ils ne servent jamais de source pour une fonctionnalité en jeu.
- Les requêtes d'analyse ne sont jamais exécutées sur les bases MariaDB de production.
