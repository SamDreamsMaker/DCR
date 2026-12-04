# Déploiement

- Stratégie blue/green : deux versions d'un même service coexistent pendant la bascule.
- Conséquence : toute migration de schéma est rétrocompatible et suit le schéma *expand/contract* en deux livraisons (ajout d'abord, suppression à la livraison suivante).
- Toute nouvelle fonctionnalité est livrée derrière un drapeau `flagd`, désactivé par défaut.
- Fenêtres de mise en production : mardi et jeudi, de 10 h à 16 h.
- Retour arrière : bascule vers la version précédente en moins de 5 minutes ; une migration ne doit jamais l'empêcher.
