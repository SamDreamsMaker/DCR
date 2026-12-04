### Tâche T1

| Mesure | classique (Glob, Grep, Read) | index + Read | DCR, catalogue à plat | DCR, catalogue à niveaux | DCR, vue d'ensemble d'abord | DCR, vue d'ensemble avec groupes décrits |
|---|---|---|---|---|---|---|
| Appels d'outils vers la documentation | 15 / 15 | 15 / 15 | - | 2 / 2 | 2 / 2 | 2 / 2 |
| dont appels en échec | 0 / 0 | 0 / 0 | - | 0 / 0 | 0 / 0 | 0 / 0 |
| Requêtes au modèle (allers-retours) | 5 / 5 | 4 / 4 | - | 3 / 3 | 3 / 3 | 3 / 3 |
| Octets de documentation reçus | 12534 / 13192 | 33395 / 33510 | - | 31367 / 31367 | 15539 / 15539 | 16737 / 16737 |
| Tokens ajoutés au contexte par le travail | 7614 / 7885 | 17036 / 17151 | - | 14276 / 14248 | 6938 / 6938 | 7380 / 7375 |
| Tokens de sortie | 3783 / 4076 | 3771 / 3803 | - | 2857 / 2883 | 2856 / 2850 | 2650 / 2782 |
| Tokens d'entrée cumulés (toutes requêtes) | 45679 / 45982 | 64992 / 65916 | - | 34914 / 34886 | 21534 / 21534 | 22415 / 22410 |
| Durée (s) | 26.8 / 25.8 | 24.5 / 24.2 | - | 23.5 / 19.5 | 20.1 / 20.5 | 18.8 / 19.0 |
| Coût rapporté par la session ($) | 0.0767 / 0.0761 | 0.1154 / 0.1115 | - | 0.0922 / 0.0879 | 0.0622 / 0.0577 | 0.0575 / 0.0439 |
| Faits restitués (sur 15) | 12 / 12 | 13 / 14 | - | 14 / 15 | 14 / 15 | 13 / 14 |
| Pièges déclenchés | 0 / 0 | 0 / 0 | - | 0 / 0 | 0 / 0 | 0 / 0 |
| Accès hors périmètre | 0 / 0 | 0 / 0 | - | 0 / 0 | 0 / 0 | 0 / 0 |

### Tâche T2

| Mesure | classique (Glob, Grep, Read) | index + Read | DCR, catalogue à plat | DCR, catalogue à niveaux | DCR, vue d'ensemble d'abord | DCR, vue d'ensemble avec groupes décrits |
|---|---|---|---|---|---|---|
| Appels d'outils vers la documentation | 12 / 14 | 16 / 15 | - | 2 / 2 | 3 / 3 | 3 / 3 |
| dont appels en échec | 0 / 1 | 0 / 0 | - | 0 / 0 | 0 / 0 | 0 / 0 |
| Requêtes au modèle (allers-retours) | 5 / 8 | 4 / 4 | - | 3 / 3 | 4 / 4 | 4 / 4 |
| Octets de documentation reçus | 10291 / 15670 | 33708 / 33233 | - | 32055 / 32384 | 23049 / 20064 | 21480 / 24369 |
| Tokens ajoutés au contexte par le travail | 6366 / 9799 | 17342 / 17041 | - | 14528 / 14738 | 10589 / 9253 | 9750 / 11123 |
| Tokens de sortie | 3622 / 4171 | 4405 / 3735 | - | 3217 / 2569 | 2748 / 3010 | 2633 / 3001 |
| Tokens d'entrée cumulés (toutes requêtes) | 41882 / 81993 | 64137 / 64522 | - | 35229 / 35440 | 37123 / 35903 | 37477 / 38938 |
| Durée (s) | 26.2 / 28.8 | 28.8 / 24.0 | - | 21.9 / 17.7 | 20.9 / 20.4 | 19.0 / 20.3 |
| Coût rapporté par la session ($) | 0.0699 / 0.0882 | 0.1229 / 0.1103 | - | 0.0969 / 0.0867 | 0.077 / 0.0698 | 0.0681 / 0.0623 |
| Faits restitués (sur 15) | 11 / 12 | 15 / 15 | - | 15 / 14 | 14 / 14 | 15 / 15 |
| Pièges déclenchés | 0 / 0 | 0 / 0 | - | 0 / 0 | 0 / 0 | 0 / 0 |
| Accès hors périmètre | 0 / 0 | 0 / 0 | - | 0 / 0 | 0 / 0 | 0 / 0 |

### Données brutes par exécution

| Run | Appels doc | Échecs | Requêtes | Octets doc | Ctx + | Sortie | Entrée cumulée | Durée s | Faits | Manqués |
|---|---|---|---|---|---|---|---|---|---|---|
| hxa-t1-1 | 15 | 0 | 5 | 12534 | 7614 | 3783 | 45679 | 26.8 | 12/15 | gateway, migration, slo |
| hxa-t1-2 | 15 | 0 | 5 | 13192 | 7885 | 4076 | 45982 | 25.8 | 12/15 | gateway, migration, slo |
| hxa-t2-1 | 12 | 0 | 5 | 10291 | 6366 | 3622 | 41882 | 26.2 | 11/15 | slo, load-test, flag, scope |
| hxa-t2-2 | 14 | 1 | 8 | 15670 | 9799 | 4171 | 81993 | 28.8 | 12/15 | slo, load-test, flag |
| hxb-t1-1 | 15 | 0 | 4 | 33395 | 17036 | 3771 | 64992 | 24.5 | 13/15 | gateway, scope |
| hxb-t1-2 | 15 | 0 | 4 | 33510 | 17151 | 3803 | 65916 | 24.2 | 14/15 | gateway |
| hxb-t2-1 | 16 | 0 | 4 | 33708 | 17342 | 4405 | 64137 | 28.8 | 15/15 | - |
| hxb-t2-2 | 15 | 0 | 4 | 33233 | 17041 | 3735 | 64522 | 24.0 | 15/15 | - |
| hxd-t1-1 | 2 | 0 | 3 | 31367 | 14276 | 2857 | 34914 | 23.5 | 14/15 | gateway |
| hxd-t1-2 | 2 | 0 | 3 | 31367 | 14248 | 2883 | 34886 | 19.5 | 15/15 | - |
| hxd-t2-1 | 2 | 0 | 3 | 32055 | 14528 | 3217 | 35229 | 21.9 | 15/15 | - |
| hxd-t2-2 | 2 | 0 | 3 | 32384 | 14738 | 2569 | 35440 | 17.7 | 14/15 | slo |
| hxe-t1-1 | 2 | 0 | 3 | 15539 | 6938 | 2856 | 21534 | 20.1 | 14/15 | gateway |
| hxe-t1-2 | 2 | 0 | 3 | 15539 | 6938 | 2850 | 21534 | 20.5 | 15/15 | - |
| hxe-t2-1 | 3 | 0 | 4 | 23049 | 10589 | 2748 | 37123 | 20.9 | 14/15 | scope |
| hxe-t2-2 | 3 | 0 | 4 | 20064 | 9253 | 3010 | 35903 | 20.4 | 14/15 | scope |
| hxf-t1-1 | 2 | 0 | 3 | 16737 | 7380 | 2650 | 22415 | 18.8 | 13/15 | gateway, scope |
| hxf-t1-2 | 2 | 0 | 3 | 16737 | 7375 | 2782 | 22410 | 19.0 | 14/15 | gateway |
| hxf-t2-1 | 3 | 0 | 4 | 21480 | 9750 | 2633 | 37477 | 19.0 | 15/15 | - |
| hxf-t2-2 | 3 | 0 | 4 | 24369 | 11123 | 3001 | 38938 | 20.3 | 15/15 | - |
