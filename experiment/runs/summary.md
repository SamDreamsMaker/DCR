### Tâche T1

| Mesure | classique (Glob, Grep, Read) | index + Read | DCR |
|---|---|---|---|
| Appels d'outils vers la documentation | 28 / 20 | 18 / 19 | 4 / 4 |
| dont appels en échec | 0 / 0 | 0 / 0 | 1 / 1 |
| Requêtes au modèle (allers-retours) | 9 / 10 | 9 / 9 | 9 / 10 |
| Octets de documentation reçus | 18487 / 14388 | 15606 / 16141 | 15708 / 15708 |
| Tokens ajoutés au contexte par le travail | 26133 / 22972 | 25847 / 26719 | 24011 / 21055 |
| Tokens de sortie | 11409 / 10058 | 12427 / 12336 | 10871 / 7550 |
| Tokens d'entrée cumulés (toutes requêtes) | 611817 / 652953 | 618153 / 613403 | 596765 / 661459 |
| Durée (s) | 79.8 / 70.4 | 83.3 / 86.6 | 85.7 / 68.9 |
| Faits restitués (sur 15) | 15 / 13 | 13 / 14 | 14 / 14 |
| Pièges déclenchés | 0 / 0 | 0 / 0 | 0 / 0 |
| Accès hors périmètre | 0 / 0 | 0 / 0 | 0 / 0 |

### Tâche T2

| Mesure | classique (Glob, Grep, Read) | index + Read | DCR |
|---|---|---|---|
| Appels d'outils vers la documentation | 28 / 27 | 19 / 20 | 4 / 2 |
| dont appels en échec | 0 / 0 | 0 / 0 | 1 / 0 |
| Requêtes au modèle (allers-retours) | 10 / 8 | 9 / 10 | 7 / 7 |
| Octets de documentation reçus | 18487 / 18911 | 16452 / 16863 | 15966 / 15203 |
| Tokens ajoutés au contexte par le travail | 27863 / 24898 | 24400 / 24609 | 21166 / 20046 |
| Tokens de sortie | 12930 / 10184 | 10900 / 10472 | 8055 / 7170 |
| Tokens d'entrée cumulés (toutes requêtes) | 693233 / 525452 | 614537 / 684762 | 444932 / 457248 |
| Durée (s) | 89.4 / 71.5 | 77.7 / 76.8 | 66.0 / 62.4 |
| Faits restitués (sur 15) | 15 / 15 | 15 / 15 | 15 / 15 |
| Pièges déclenchés | 0 / 0 | 0 / 0 | 0 / 0 |
| Accès hors périmètre | 0 / 0 | 0 / 0 | 0 / 0 |

### Données brutes par exécution

| Run | Appels doc | Échecs | Requêtes | Octets doc | Ctx + | Sortie | Entrée cumulée | Durée s | Faits | Manqués |
|---|---|---|---|---|---|---|---|---|---|---|
| a-t1-1 | 28 | 0 | 9 | 18487 | 26133 | 11409 | 611817 | 79.8 | 15/15 | - |
| a-t1-2 | 20 | 0 | 10 | 14388 | 22972 | 10058 | 652953 | 70.4 | 13/15 | gateway, api |
| a-t2-1 | 28 | 0 | 10 | 18487 | 27863 | 12930 | 693233 | 89.4 | 15/15 | - |
| a-t2-2 | 27 | 0 | 8 | 18911 | 24898 | 10184 | 525452 | 71.5 | 15/15 | - |
| b-t1-1 | 18 | 0 | 9 | 15606 | 25847 | 12427 | 618153 | 83.3 | 13/15 | gateway, scope |
| b-t1-2 | 19 | 0 | 9 | 16141 | 26719 | 12336 | 613403 | 86.6 | 14/15 | gateway |
| b-t2-1 | 19 | 0 | 9 | 16452 | 24400 | 10900 | 614537 | 77.7 | 15/15 | - |
| b-t2-2 | 20 | 0 | 10 | 16863 | 24609 | 10472 | 684762 | 76.8 | 15/15 | - |
| c-t1-1 | 4 | 1 | 9 | 15708 | 24011 | 10871 | 596765 | 85.7 | 14/15 | gateway |
| c-t1-2 | 4 | 1 | 10 | 15708 | 21055 | 7550 | 661459 | 68.9 | 14/15 | gateway |
| c-t2-1 | 4 | 1 | 7 | 15966 | 21166 | 8055 | 444932 | 66.0 | 15/15 | - |
| c-t2-2 | 2 | 0 | 7 | 15203 | 20046 | 7170 | 457248 | 62.4 | 15/15 | - |
