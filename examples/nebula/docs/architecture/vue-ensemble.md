# Vue d'ensemble de l'architecture

Nébula Arena est un jeu d'arène multijoueur. Son backend se compose de :

| Composant | Rôle |
|---|---|
| Serveurs de jeu Unreal (dédiés) | Simulent les parties ; ce sont les clients du backend |
| `gateway` | Passerelle API, unique point d'entrée du backend |
| `inventory-svc` | Objets possédés par les joueurs |
| `profile-svc` | Comptes, pseudonymes, préférences |
| `match-svc` | Files d'attente, parties, résultats |
| MariaDB 10.11 | Stockage durable, un schéma par service |
| Redis 7 | Cache en mémoire |
| `outbox-relay` | Publie les événements métier sur le flux `nebula.events` |

## Flux nominal

1. Un serveur de jeu appelle `gateway` en HTTPS.
2. `gateway` authentifie l'appel puis le route vers le service propriétaire.
3. Le service lit et écrit dans son schéma MariaDB et, si besoin, dans Redis.
4. Les changements d'état sont publiés sous forme d'événements par `outbox-relay`.

## Documents liés

Les règles impératives sont dans `architecture/regles-backend.md`. Chaque service a sa fiche dans `services/`.
