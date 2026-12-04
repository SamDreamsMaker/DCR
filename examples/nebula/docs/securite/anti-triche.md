# Économie et anti-triche

- Le backend fait autorité : un serveur de jeu propose une opération, le service la valide. Aucune quantité ni aucun propriétaire n'est accepté sans vérification en base.
- Tout transfert d'objet ou de monnaie entre joueurs est inscrit dans la table `economy_audit` (qui, quoi, quand, clé d'idempotence), dans la même transaction que le transfert.
- Les lignes de `economy_audit` sont conservées 400 jours.
- Plafond anti-abus : 20 transferts par joueur et par heure ; au-delà, réponse `429` avec le code `TRANSFER_RATE_LIMITED`.
- Un compte créé depuis moins de 72 heures ne peut ni donner ni recevoir d'objet.
