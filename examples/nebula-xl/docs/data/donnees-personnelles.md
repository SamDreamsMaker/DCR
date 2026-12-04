# Données personnelles (RGPD)

- Le pseudonyme (`display_name`) est une donnée personnelle ; `player_id` est un identifiant pseudonymisé.
- Quand un joueur demande la suppression de son compte, `profile-svc` émet l'événement `profile.deleted`. Chaque service qui détient des données de ce joueur les supprime ou les anonymise dans un délai de 30 jours.
- Un service autre que `profile-svc` ne stocke pas le pseudonyme : il conserve `player_id` et demande le pseudonyme à `profile-svc` au moment de l'affichage.
- Les exports destinés à l'analyse ne contiennent que des `player_id`.
