# Service courrier (`mail-svc`)

Délivre les annonces système dans la boîte de réception du joueur.

## Données (schéma `mail`)

- `mailboxes` : données principales.
- `mail_items` : données associées.

## API

- `GET /v2/mail` : lecture, réponse mise en cache 107 secondes.
- `POST /v2/mail` : création ou modification.

## Événements publiés

`mail.created`, `mail.updated`.

## Limite

Une annonce non lue expire après 45 jours.

## Suivi du document

- Responsable : équipe plateforme.
- Dernière relecture : juillet 2026 ; prochaine relecture dans 3 mois.
- Questions et corrections : canal `#nebula-docs`, avec l'étiquette `svc-mail`.
- Historique : 13 révisions depuis la création ; les versions précédentes sont dans l'historique du dépôt.
