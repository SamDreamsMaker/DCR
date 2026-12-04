# Observabilité

- Tout nouvel endpoint déclare un objectif de latence : p95 inférieur à 250 ms, mesuré à `gateway`.
- Métriques au format Prometheus, préfixées par le nom du service, par exemple `inventory_grants_total`.
- Journaux en JSON structuré ; l'identifiant de trace est propagé par l'en-tête `x-trace-id`.
- Aucune donnée personnelle dans les journaux : on y écrit `player_id`, jamais le pseudonyme.
- Un tableau de bord et une alerte sur le taux d'erreurs (seuil de 1 % sur 5 minutes) accompagnent chaque nouvelle fonctionnalité.
