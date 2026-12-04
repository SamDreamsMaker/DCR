# Webhooks sortants (partenaires)

- Les partenaires tournois reçoivent certains événements par webhook HTTPS.
- Chaque envoi est signé en HMAC-SHA256 dans l'en-tête `X-Nebula-Signature`.
- En cas d'échec, 6 nouvelles tentatives avec attente exponentielle, puis abandon et alerte.
- Un partenaire dispose de 5 secondes pour répondre.
- La liste des événements exposés est fixée par contrat ; elle ne contient aucune donnée d'inventaire.
