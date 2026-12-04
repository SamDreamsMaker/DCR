### Tâche T1

| Mesure | classique (Glob, Grep, Read) | index + Read | DCR, catalogue à plat | DCR, catalogue à niveaux |
|---|---|---|---|---|
| Appels d'outils vers la documentation | 30 / 48 | 23 / 27 | 3 / 3 | 6 / 7 |
| dont appels en échec | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Requêtes au modèle (allers-retours) | 11 / 19 | 10 / 12 | 8 / 7 | 11 / 10 |
| Octets de documentation reçus | 31081 / 45496 | 39209 / 42035 | 35254 / 32585 | 26424 / 24301 |
| Tokens ajoutés au contexte par le travail | 31833 / 43913 | 39238 / 39859 | 30313 / 31441 | 27259 / 26275 |
| Tokens de sortie | 11088 / 16360 | 14308 / 14089 | 8235 / 9896 | 8848 / 9121 |
| Tokens d'entrée cumulés (toutes requêtes) | 772039 / 1486629 | 779597 / 953590 | 579640 / 500097 | 761411 / 686377 |
| Durée (s) | 89.7 / 118.1 | 99.6 / 100.1 | 66.6 / 78.5 | 76.4 / 81.8 |
| Faits restitués (sur 15) | 13 / 15 | 13 / 15 | 14 / 13 | 14 / 14 |
| Pièges déclenchés | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Accès hors périmètre | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

### Tâche T2

| Mesure | classique (Glob, Grep, Read) | index + Read | DCR, catalogue à plat | DCR, catalogue à niveaux |
|---|---|---|---|---|
| Appels d'outils vers la documentation | 45 / 30 | 28 / 29 | 3 / 4 | 6 / 5 |
| dont appels en échec | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Requêtes au modèle (allers-retours) | 14 / 15 | 10 / 13 | 7 / 13 | 11 / 9 |
| Octets de documentation reçus | 57729 / 67221 | 41859 / 46873 | 34464 / 36782 | 30922 / 28874 |
| Tokens ajoutés au contexte par le travail | 46820 / 49640 | 39029 / 44592 | 31432 / 38064 | 32476 / 28167 |
| Tokens de sortie | 14529 / 13744 | 13830 / 16740 | 9725 / 14606 | 12306 / 9156 |
| Tokens d'entrée cumulés (toutes requêtes) | 1084981 / 1150696 | 758928 / 1083399 | 503621 / 1034740 | 786943 / 620119 |
| Durée (s) | 103.7 / 110.9 | 99.4 / 120.8 | 78.6 / 108.5 | 95.1 / 78.4 |
| Faits restitués (sur 15) | 15 / 15 | 15 / 14 | 14 / 15 | 15 / 15 |
| Pièges déclenchés | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Accès hors périmètre | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

### Données brutes par exécution

| Run | Appels doc | Échecs | Requêtes | Octets doc | Ctx + | Sortie | Entrée cumulée | Durée s | Faits | Manqués |
|---|---|---|---|---|---|---|---|---|---|---|
| xa-t1-1 | 30 | 0 | 11 | 31081 | 31833 | 11088 | 772039 | 89.7 | 13/15 | gateway, scope |
| xa-t1-2 | 48 | 0 | 19 | 45496 | 43913 | 16360 | 1486629 | 118.1 | 15/15 | - |
| xa-t2-1 | 45 | 0 | 14 | 57729 | 46820 | 14529 | 1084981 | 103.7 | 15/15 | - |
| xa-t2-2 | 30 | 0 | 15 | 67221 | 49640 | 13744 | 1150696 | 110.9 | 15/15 | - |
| xb-t1-1 | 23 | 0 | 10 | 39209 | 39238 | 14308 | 779597 | 99.6 | 13/15 | gateway, scope |
| xb-t1-2 | 27 | 0 | 12 | 42035 | 39859 | 14089 | 953590 | 100.1 | 15/15 | - |
| xb-t2-1 | 28 | 0 | 10 | 41859 | 39029 | 13830 | 758928 | 99.4 | 15/15 | - |
| xb-t2-2 | 29 | 0 | 13 | 46873 | 44592 | 16740 | 1083399 | 120.8 | 14/15 | load-test |
| xc-t1-1 | 3 | 0 | 8 | 35254 | 30313 | 8235 | 579640 | 66.6 | 14/15 | gateway |
| xc-t1-2 | 3 | 0 | 7 | 32585 | 31441 | 9896 | 500097 | 78.5 | 13/15 | gateway, scope |
| xc-t2-1 | 3 | 0 | 7 | 34464 | 31432 | 9725 | 503621 | 78.6 | 14/15 | load-test |
| xc-t2-2 | 4 | 0 | 13 | 36782 | 38064 | 14606 | 1034740 | 108.5 | 15/15 | - |
| xd-t1-1 | 6 | 0 | 11 | 26424 | 27259 | 8848 | 761411 | 76.4 | 14/15 | gateway |
| xd-t1-2 | 7 | 0 | 10 | 24301 | 26275 | 9121 | 686377 | 81.8 | 14/15 | gateway |
| xd-t2-1 | 6 | 0 | 11 | 30922 | 32476 | 12306 | 786943 | 95.1 | 15/15 | - |
| xd-t2-2 | 5 | 0 | 9 | 28874 | 28167 | 9156 | 620119 | 78.4 | 15/15 | - |
