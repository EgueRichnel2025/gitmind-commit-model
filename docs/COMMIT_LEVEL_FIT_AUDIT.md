# Audit de couverture — sérialisation au niveau commit

**Date :** 30 novembre 2026
**Budget encodeur :** 512 tokens
**Corpus :** `commit_chronicle_f4_repaired`
**Partitions lues :** `train` et `validation` uniquement. Le split `test` n'a pas été ouvert.

## Résultats

| Mesure | Train | Validation |
|---|---:|---:|
| Commits uniques | 7 334 986 | 1 488 143 |
| Exemples/chunks observés | 29 068 229 | 5 718 143 |
| Commits multi-chunks | 4 525 949 (61,70 %) | 891 874 (59,93 %) |
| Fit certain : un seul chunk complet | 2 809 037 (38,30 %) | 596 269 (40,07 %) |
| Rejet certain : au moins un fichier découpé en plusieurs fenêtres | 2 768 617 (37,75 %) | 539 563 (36,26 %) |
| Cas ambigus : plusieurs fichiers, chacun sur une fenêtre | 1 757 332 (23,95 %) | 352 311 (23,68 %) |
| **Borne basse de couverture** | **38,30 %** | **40,07 %** |
| **Borne haute de couverture** | **62,25 %** | **63,74 %** |

Sur train et validation réunis, cela représente 8 823 129 commits : entre 3 405 306 et 5 514 949 pourraient tenir dans une entrée complète de 512 tokens, soit une couverture comprise entre **38,60 % et 62,51 %**.

## Interprétation des catégories

- **Fit certain :** le commit est représenté par un seul chunk complet. Le constructeur a déjà contrôlé que l'entrée respecte le budget de 512 tokens.
- **Rejet certain :** au moins une section de fichier a nécessité plusieurs fenêtres. La section complète dépasse donc à elle seule le budget disponible ; ajouter les autres fichiers ne peut pas rendre le commit compatible.
- **Ambigu :** plusieurs sections de fichiers tiennent chacune dans une fenêtre, mais leur sérialisation commune peut dépasser ou non 512 tokens. Les données Parquet traitées ne conservent pas les diffs bruts ; les seules métadonnées ne permettent pas de trancher cette catégorie sans reconstruction ciblée.

Les bornes sont donc intentionnellement prudentes : la borne basse ne compte que les fits certains ; la borne haute suppose que tous les cas ambigus tiennent. Ce ne sont pas des estimations ponctuelles de la couverture finale.

## Intégrité et limites

- Les 291 shards train et 58 shards validation ont été parcourus.
- Les lignes observées correspondent aux manifestes : 29 068 229 train et 5 718 143 validation.
- Train : aucune divergence entre le nombre de chunks observés et le `chunk_count` déclaré.
- Validation : 1 390 commits présentent une divergence entre les lignes observées et le nombre de chunks déclaré. Ils ne sont pas classés comme fits certains ; ils restent ambigus sauf si une section multi-chunk observée prouve déjà le rejet.
- Le rapport JSON complet, avec les distributions de chunks et de sections de fichiers, est conservé dans `reports/commit_level_fit_audit_20261130.json`.
- Aucun fichier du corpus n'a été modifié. Aucun entraînement ni chargement de checkpoint n'a été lancé.

## Décision

**Ne pas remplacer le pipeline `per_file_token_windows` par `commit_level_fit_only` sur tout le corpus.** La couverture garantie n'est que de 38 à 40 %, et même la borne haute reste autour de 62 à 64 %. La stratégie commit-level est utile comme sous-corpus de supervision propre, mais elle éliminerait une part importante des commits longs.

Étape scientifique suivante : échantillonner les cas ambigus, reconstruire leurs entrées complètes avec le tokenizer CodeT5 épinglé, puis comparer les deux stratégies sur un sous-ensemble commun à budget d'entraînement comparable. Pour les commits longs, étudier ensuite une représentation hiérarchique ou une agrégation multi-chunks plutôt que d'attribuer indépendamment le message global à chaque fragment.
