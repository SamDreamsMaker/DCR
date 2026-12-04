# Architecture 2021 (OBSOLÈTE)

> Document conservé pour l'historique. Il ne décrit plus le système et ne doit pas servir de référence. Il est remplacé par `architecture/regles-backend.md`.

En 2021, les serveurs de jeu Unreal se connectaient directement à MariaDB et appelaient des procédures stockées (`sp_grant_item`, `sp_transfer_item`). Le cache Redis était écrit par les serveurs de jeu eux-mêmes, sans TTL.

Cette architecture a été abandonnée en 2023, après plusieurs incidents de duplication d'objets.
