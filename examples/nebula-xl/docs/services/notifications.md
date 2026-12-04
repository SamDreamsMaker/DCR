# Service notifications (`notify-svc`)

Envoie les notifications aux joueurs (application mobile compagnon).

- Consomme les événements du flux `nebula.events` ; n'expose aucune API aux serveurs de jeu.
- Quota : 5 notifications par joueur et par jour.
- Aucune notification entre 22 h et 8 h, heure locale du joueur.
- Les modèles de message sont traduits dans 9 langues.
