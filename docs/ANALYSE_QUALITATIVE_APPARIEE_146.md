# Analyse exploratoire des prédictions appariées — 146 commits

Date : 2026-11-30
Source : ~/Téléchargements/supervision_strategies_pilot500_146.json
Taille : 172 463 octets ; 4 324 lignes
SHA-256 du résultat : 756683707989ee2d1f3c5bb3787920234ea2f066592bd8f7a05a06874b3b39e3

## Périmètre vérifié

- 146 enregistrements ; 146 identifiants de commit uniques.
- Split validation uniquement ; test_split_read = false.
- Aucun entraînement ; training_performed = false.
- Même checkpoint et mêmes paramètres de génération pour les deux représentations.
- Le résultat référence le manifeste d'échantillon SHA-256 ee5e419f001c724a827c5a5ccd5effa3238f2f6c15b06a5cca7f408b1e1ac219.

## Constat principal : seuls 36 cas apportent un contraste multi-fichiers

Répartition par nombre de fichiers :

| Fichiers dans le commit | Nombre de commits | Prédictions identiques | Prédictions différentes |
|---:|---:|---:|---:|
| 1 | 110 | 110 | 0 |
| 2 | 30 | 3 | 27 |
| 3 | 5 | 0 | 5 |
| 4 | 1 | 0 | 1 |
| **Total** | **146** | **113** | **33** |

Pour les 110 commits à un seul fichier, les longueurs d'entrée historique et commit complet sont égales dans les 110 cas, et les prédictions sont exactement identiques. Ils n'apportent donc aucun changement observé entre les deux conditions. Le contraste empirique sur les commits multi-fichiers porte sur **36 exemples seulement**.

Les commits multi-fichiers reçoivent des entrées plus longues :

| Nombre de fichiers | Tokens historiques moyens | Tokens commit complet moyens |
|---:|---:|---:|
| 2 | 185,6 | 360,8 |
| 3 | 114,4 | 405,8 |
| 4 | 54,0 | 484,0 |

Le traitement combine donc deux effets : davantage de fichiers visibles et davantage de tokens de contexte. Cette expérience ne les sépare pas.

## Résultats ciblés sur les 36 commits multi-fichiers

Les deltas sont calculés par commit : score commit complet moins score historique.

| Métrique par exemple | Delta moyen | Améliorations | Égalités | Régressions | IC 95 % bootstrap apparié |
|---|---:|---:|---:|---:|---:|
| Token F1 | +0,00143 | 10 | 16 | 10 | [−0,04001 ; +0,04613] |
| ROUGE-L F1 | +0,01189 | 9 | 19 | 8 | [−0,03330 ; +0,06501] |

Bootstrap exploratoire : 10 000 rééchantillonnages avec remise des 36 deltas appariés, graine 20261130. Les deux intervalles incluent zéro. L'échantillon ne démontre donc pas un bénéfice systématique du commit complet, même sur les commits multi-fichiers.

### Détail par taille de commit

| Fichiers | n | Delta moyen Token F1 | Gains / égalités / pertes F1 | Delta moyen ROUGE-L | Gains / égalités / pertes ROUGE-L |
|---:|---:|---:|---:|---:|---:|
| 2 | 30 | −0,00634 | 6 / 16 / 8 | +0,00919 | 6 / 19 / 5 |
| 3 | 5 | +0,03277 | 3 / 0 / 2 | +0,02605 | 2 / 0 / 3 |
| 4 | 1 | +0,07778 | 1 / 0 / 0 | +0,02222 | 1 / 0 / 0 |

Les sous-groupes de 3 et 4 fichiers sont beaucoup trop petits pour soutenir une conclusion généralisable. Le groupe de 2 fichiers est lui-même partagé : Token F1 moyen en baisse, ROUGE-L moyen en hausse.

## Cas illustratifs

### Cas où l'entrée complète aide nettement les métriques

Référence : "Creating new version 0.20.2"

- Historique : "Update package-lock.json and package-lock.json"
- Commit complet : "Update version to 0.20.2"
- Delta Token F1 : +0,55 ; delta ROUGE-L : +0,6667.

Ici, le contexte complet permet de produire le numéro de version, plus proche de la référence.

### Cas où l'entrée complète dégrade la prédiction

Référence : "chore(ses): v0.10.3"

- Historique : "Update version to 0.10.3"
- Commit complet : "Update latest version in SES.md"
- Delta Token F1 : −0,2092 ; delta ROUGE-L : −0,1818.

La fenêtre historique était ici plus fidèle à la référence.

### Cas de génération toujours défaillante

Référence : "Disable the schema validation in Auth"

- Historique : "[src] Add validation logic to AuthorizationValidatorStorage"
- Commit complet : "[src] Add authorization validation logic to ServerAction.BOOTSTRAP_STARTUP ..." (répétition du même identifiant)

Le contexte complet n'empêche pas la répétition et ne restitue pas l'intention de désactiver la validation. Ce type de sortie confirme que les métriques de recouvrement lexical ne suffisent pas à évaluer la qualité fonctionnelle.

## Limites et précautions statistiques

1. Le bootstrap initial sur n=146 inclut 110 cas à un fichier dont les prédictions sont identiques. Il décrit la moyenne sur l'ensemble du sous-échantillon, mais dilue l'effet observé sur les commits multi-fichiers. Les IC sur n=36 sont plus pertinents pour cette question ciblée.
2. L'analyse repose sur des scores automatiques par exemple et quelques cas illustratifs. Ce n'est pas une revue humaine complète des 36 commits.
3. Exact Match reste à 0/146 dans les deux conditions.
4. Les améliorations de SacreBLEU et de validation loss présentées dans le rapport agrégé n'ont pas d'intervalle bootstrap dans le JSON fourni ; elles restent descriptives.
5. La taille du contexte varie fortement selon le nombre de fichiers. L'expérience ne permet pas d'isoler l'effet de l'information multi-fichiers de l'effet de longueur.
6. Le fichier de résultat référence un manifeste avec le SHA-256 ee5e419f..., alors que la copie locale actuellement présente dans artifacts/evaluation/supervision_comparison_sample.json a le SHA-256 2e77c58620c1f54351f26b91cbb44202c3fe388ad90800f36b9a5b4ae0e0845a. Cette copie locale n'est donc pas le manifeste exact identifié par le résultat. Les prédictions et scores de ce rapport proviennent directement du JSON téléchargé ; la reconstruction exacte des entrées devra attendre la récupération du manifeste correspondant au SHA annoncé.

## Préparation de la revue humaine

Un fichier CSV de revue aveugle a été généré pour les 36 cas multi-fichiers : `artifacts/evaluation/paired_human_review_36_blind.csv`. Les deux sorties sont présentées sous les étiquettes A/B, avec ordre tiré au sort de façon reproductible (seed `20261130`). La table de correspondance des conditions est séparée dans `artifacts/evaluation/paired_human_review_36_key.csv` et ne doit être consultée qu'après la notation.

**Récupération effectuée le 30-11-2026 :** les diffs des 36 cas ont été reconstruits à partir des six shards validation échantillonnés, avec le tokenizer `Salesforce/codet5-small` épinglé à `b1ee9570c289f21b5922b9c768a1ce12957bf968`. Les 146 IDs, références, nombres de fichiers/fenêtres, longueurs d'entrée complète et longueurs de fenêtre historique sélectionnée correspondent au JSON d'évaluation. Les 146 séquences commit-level reconstruites correspondent exactement aux `input_ids` du manifeste local ; les fenêtres historiques sélectionnées correspondent également à ce manifeste. Le SHA-256 du manifeste local diffère toutefois de celui annoncé dans le JSON Colab : nous avons donc une forte cohérence structurelle et tokenisée, mais pas la preuve que les octets du manifeste Colab sont identiques.

Les deux dossiers de travail contenant les diffs complets ont été créés localement dans `~/Téléchargements/REVUE_GITMIND_36_DIFFS_LOCAUX.md` et `~/Téléchargements/REVUE_GITMIND_36_DIFFS_AVEUGLE.md`. Les diffs bruts restent hors du dépôt public pour ne pas republier le contenu du corpus. Un environnement temporaire `/tmp/gitmind-review-env` a été créé ; aucune dépendance système ou du projet n'a été modifiée.

## Décision

- Conserver la fenêtre historique comme référence actuelle.
- Garder l'entrée commit complète comme candidate expérimentale pour les commits multi-fichiers, sans la déclarer supérieure.
- Ne pas modifier le checkpoint et ne pas lancer d'entraînement sur la base de ce pilote.
- Maintenir les gates indépendantes de provenance, licence, quasi-doublons et familles de dépôts.

## Suite recommandée

Faire noter en aveugle le pack local `~/Téléchargements/REVUE_GITMIND_36_DIFFS_AVEUGLE.md` à au moins un évaluateur humain indépendant ; conserver la clé `paired_human_review_36_key.csv` séparée jusqu'à la fin de la notation. Comparer ensuite cette évaluation indépendante à la pré-évaluation assistée enregistrée dans `artifacts/evaluation/paired_assistant_review_36.csv`. Récupérer le manifeste exact Colab si une reproduction bit-à-bit est nécessaire.
