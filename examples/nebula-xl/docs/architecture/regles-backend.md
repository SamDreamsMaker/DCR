# Règles d'architecture backend (impératives)

Ces règles s'appliquent à toute évolution du backend. Une dérogation exige un ADR.

1. **Aucun accès direct aux données depuis les serveurs de jeu.** Les serveurs Unreal ne communiquent jamais directement avec MariaDB ni avec Redis : tous les échanges passent par `gateway`.
2. **Un service, un schéma.** Chaque service est seul propriétaire de son schéma MariaDB. Un service ne lit ni n'écrit dans le schéma d'un autre : il passe par son API ou par ses événements.
3. **Appels entre services.** Ils transitent par `gateway` (HTTP interne), avec un délai maximal de 800 ms et au plus 2 tentatives.
4. **Idempotence.** Tout endpoint qui modifie un état exige l'en-tête `Idempotency-Key`. La clé et sa réponse sont conservées 24 h ; un rejeu renvoie la réponse d'origine.
5. **Pas de double écriture.** Un changement d'état et l'événement qui l'annonce sont écrits dans la même transaction (voir ADR-007, outbox).
6. **Redis n'est jamais une source de vérité** (voir `data/redis.md`).
