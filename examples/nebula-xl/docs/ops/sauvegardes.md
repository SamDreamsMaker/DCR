# Sauvegardes

- Sauvegarde complète de chaque base MariaDB toutes les nuits à 02 h 00, journaux binaires archivés en continu.
- Les sauvegardes sont conservées 35 jours.
- Un test de restauration est réalisé chaque mois sur un environnement isolé.
- Redis n'est pas sauvegardé : son contenu est reconstruit.
- Objectifs : perte de données maximale de 5 minutes, reprise en moins de 60 minutes.
