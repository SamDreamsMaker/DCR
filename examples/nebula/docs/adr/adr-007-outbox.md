# ADR-007 : outbox transactionnelle

**Statut :** accepté.

## Décision

Un service qui modifie un état écrit l'événement correspondant dans sa table `*_outbox`, dans la même transaction MariaDB que la modification. Il ne publie jamais directement sur le flux.

Le composant `outbox-relay` lit les tables outbox toutes les 500 ms et publie sur le flux `nebula.events`.

## Conséquences

- Livraison au moins une fois : les consommateurs doivent être idempotents.
- L'ordre n'est garanti que pour un même agrégat.
- Une ligne d'outbox publiée est purgée après 7 jours.
