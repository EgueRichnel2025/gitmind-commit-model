# Résultats — comparaison appariée des représentations d'entrée

Date : 2026-11-30  
Branche : `phase/f4-data-preprocessing`  
Échantillon : 146 commits du split `validation`  
Checkpoint : `GitMind/checkpoints/pilot-500-steps`  
Manifeste : `supervision_comparison_sample.json`  
SHA-256 du manifeste : `ee5e419f001c724a827c5a5ccd5effa3238f2f6c15b06a5cca7f408b1e1ac219`

## Question expérimentale

À poids fixes, le checkpoint pilote CodeT5-small génère-t-il de meilleurs messages à partir de l'entrée reconstituée du commit complet qu'à partir d'une seule fenêtre historique de fichier ?

Il s'agit d'une **ablation de représentation à checkpoint constant**, pas d'une comparaison entre deux modèles entraînés avec deux stratégies de supervision différentes.

## Protocole exécuté

- Split `validation` uniquement ; 146 commit IDs identiques dans les deux conditions.
- Condition historique : une fenêtre historique choisie de manière déterministe par SHA-256 de la graine et du `commit_id`.
- Condition commit-level : toutes les sections reconstruites du commit, dans la limite de 512 tokens.
- Même checkpoint pour les deux conditions ; aucun entraînement effectué.
- Tokenizer `Salesforce/codet5-small`, révision `b1ee9570c289f21b5922b9c768a1ce12957bf968`, vocabulaire 32 100.
- Génération déterministe : batch 1, 5 beams, 128 nouveaux tokens maximum, top-1.
- Bootstrap apparié : 10 000 répétitions, graine `20261130`.
- Runtime Colab : Python 3.13.18, PyTorch 2.14.1+cpu, Transformers 4.57.6, CPU.
- `test_split_read = false` et `training_performed = false` dans le résultat.

## Résultats agrégés

| Métrique | Fenêtre historique | Commit complet | Delta (complet − historique) |
|---|---:|---:|---:|
| Exact Match | 0,00000 | 0,00000 | 0,00000 |
| Token precision micro | 0,06010 | 0,05799 | −0,00212 |
| Token recall micro | 0,10229 | 0,10431 | +0,00202 |
| Token F1 micro | **0,07572** | 0,07454 | −0,00118 |
| Token precision macro | 0,09934 | 0,10242 | +0,00308 |
| Token recall macro | 0,11707 | 0,11785 | +0,00078 |
| Token F1 macro | 0,09047 | **0,09082** | +0,00035 |
| ROUGE-L F1 macro | 0,07764 | **0,08058** | +0,00293 |
| SacreBLEU | 0,68629 | **0,72347** | +0,03719 |
| Validation loss | 4,18478 | **4,09500** | −0,08977 |

Longueur moyenne des entrées : 212,08 tokens pour la fenêtre historique contre 261,00 pour le commit complet, soit environ 48,92 tokens de plus (+23,1 %).

## Incertitude — bootstrap apparié

Les deltas sont calculés comme `commit-level − historique` sur les scores de chaque exemple, puis rééchantillonnés par paires.

| Score par exemple | Delta moyen | IC 95 % | Conclusion |
|---|---:|---:|---|
| Token F1 (macro par exemple) | +0,000352 | [−0,009932 ; +0,011435] | Inclut zéro |
| ROUGE-L F1 (macro par exemple) | +0,002932 | [−0,008306 ; +0,015862] | Inclut zéro |
| Exact Match | 0,000000 | [0 ; 0] | Aucun exact match dans les deux conditions |

Attention : le champ bootstrap `token_f1` correspond à la moyenne des F1 **par exemple** (F1 macro), et non au Token F1 micro agrégé. Le bootstrap fourni ne donne pas d'intervalle pour SacreBLEU ni pour la validation loss ; leurs écarts restent descriptifs.

Les deux intervalles informatifs (Token F1 macro et ROUGE-L) incluent zéro. Les données ne démontrent donc pas de supériorité statistique du contexte complet sur cet échantillon.

## Interprétation

1. **Pas de gagnant établi.** Le commit complet augmente légèrement Token F1 macro, ROUGE-L, SacreBLEU et améliore la loss, tandis que le Token F1 micro diminue légèrement. Les écarts restent faibles et les IC appariés recouvrent zéro.
2. **Les deux conditions restent faibles.** Exact Match est nul dans les deux cas ; les scores lexicaux absolus restent modestes. Une petite variation de métrique ne signifie pas que les messages sont déjà satisfaisants.
3. **Contexte plus long.** Le commit complet fournit en moyenne 23,1 % de tokens supplémentaires. Cette différence de longueur fait partie du traitement comparé ; elle n'est pas isolée de l'effet multi-fichier.
4. **Portée limitée.** Le checkpoint a été entraîné avec la supervision historique. Cette expérience teste sa réaction à une entrée différente à poids fixes ; elle ne permet pas d'affirmer qu'un modèle entraîné sur des commits complets serait meilleur.
5. **Pas de validation finale.** Seul le split validation a été utilisé, conformément au protocole ; le split test reste verrouillé.

## Décision

- Conserver la stratégie historique comme référence actuelle ; ne pas la remplacer sur la base de cet essai.
- Garder la représentation commit-level comme candidate expérimentale, pas comme stratégie validée.
- Ne pas lancer un nouvel entraînement : les contrôles de provenance, licences, quasi-doublons et familles de dépôts restent des gates indépendantes (`training_authorized = false`).
- Ne pas modifier le checkpoint pilote ni le corpus F4.

## Étape de recherche suivante

Effectuer une analyse qualitative **appariée** des 146 prédictions, à partir du JSON complet produit sur Drive :

`GitMind/evaluation/supervision_strategies_pilot500_146.json`

Comparer pour chaque commit la référence, la prédiction historique, la prédiction commit-level et les scores. Stratifier au minimum par nombre de fichiers et nombre de fenêtres historiques ; repérer les cas où le contexte complet apporte une information utile, les cas neutres et les régressions. Examiner manuellement des cas représentatifs avant toute modification du schéma de supervision.

Le JSON détaillé n'était pas inclus dans le résumé textuel transmis ; aucune conclusion qualitative par commit n'est donc revendiquée dans ce rapport.
