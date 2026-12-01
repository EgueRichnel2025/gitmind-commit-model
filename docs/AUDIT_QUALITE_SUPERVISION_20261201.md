# Audit de qualité et de supervision — 2026-12-01

## Décision

Le corpus n'est pas simplement trop petit. La limite prioritaire observée est la représentation des commits : la stratégie `per_file_token_windows` découpe les modifications fichier par fichier puis attribue le message global du commit à chaque fenêtre. C'est une supervision faible explicite, documentée dans `chunking.py`.

Aucun entraînement n'a été lancé. Le corpus existant n'a pas été modifié.

## 1. Audit du corpus tokenisé F4 réparé

Échantillonnage déterministe : premier, milieu et dernier row groups de chaque shard, 32 lignes par row group.

| Indicateur | Train | Validation |
|---|---:|---:|
| Exemples échantillonnés | 27 936 | 5 568 |
| Shards couverts | 291/291 | 58/58 |
| Langages observés | 18 | 16 |
| Entrée moyenne (tokens) | 326,99 | 327,60 |
| Entrée >= 500 tokens | 10 041 (35,9 %) | 2 011 (36,1 %) |
| Cible moyenne (tokens) | 17,17 | 19,08 |
| Cible >= 120 tokens | 1 | 0 |
| Lignes dont le commit est multi-chunk (`chunk_count > 1`) | 90,81 % | 90,10 % |

Attention : les 90 % sont une proportion de lignes/exemples tokenisés, pas une proportion de commits distincts. Les commits longs génèrent plusieurs lignes et sont donc surreprésentés dans cette mesure.

## 2. Audit des diffs bruts disponibles

Les diffs bruts existent dans le cache Hugging Face local, mais le cache n'est pas complet : 2 shards train sur 61 et 8 shards validation sur 12 étaient disponibles. Échantillon : premier, milieu et dernier row groups de chaque shard disponible, 64 commits par row group.

| Indicateur | Train (n=384) | Validation (n=1 536) |
|---|---:|---:|
| Commits avec plusieurs fichiers | 52,34 % | 53,19 % |
| Commits produisant plusieurs chunks avec la stratégie actuelle | 58,59 % | 57,62 % |
| Commits complets tenant dans 512 tokens | 51,82 % | 47,20 % |
| Messages vides | 0 | 0 |
| Messages de moins de 3 mots | 3,39 % | 2,60 % |
| Fichiers modifiés par commit (moyenne / médiane / max) | 2,79 / 2 / 16 | 2,75 / 2 / 16 |
| Longueur cible (tokens, moyenne / médiane / p95 / max) | 14,42 / 11 / 36 / 70 | 16,54 / 12 / 47 / 117 |
| Tokens diff par fichier (moyenne / p95 / max) | 330 / 979 / 8 217 | 431 / 1 455 / 18 390 |

### Couverture théorique du commit complet selon le budget source

| Budget tokens | Train | Validation |
|---:|---:|---:|
| 512 | 51,8 % | 47,2 % |
| 768 | 64,8 % | 58,1 % |
| 1 024 | 69,8 % | 65,8 % |
| 1 536 | 81,2 % | 76,2 % |
| 2 048 | 86,7 % | 82,5 % |
| 3 072 | 93,0 % | 89,3 % |
| 4 096 | 96,4 % | 93,2 % |

Ces taux sont des mesures sur l'échantillon, pas des estimations exactes du corpus complet. Les budgets supérieurs à 512 ne sont pas directement utilisables avec la configuration CodeT5-small actuelle sans traiter sa limite de positions et réévaluer le modèle.

## 3. Interprétation

1. Les messages cibles ne sont pas massivement vides ou extrêmement courts dans l'échantillon. La longueur moyenne des cibles n'indique pas un problème évident de troncature à 128 tokens.
2. Plus de la moitié des commits bruts sont multi-fichiers.
3. Avec 512 tokens, moins de la moitié des commits de validation échantillonnés peuvent être présentés intégralement au modèle.
4. La stratégie actuelle crée plusieurs exemples à partir d'un commit et répète son message global sur chaque chunk. Les lignes multi-chunks représentent environ 90 % des lignes échantillonnées du dataset tokenisé F4.
5. Les taux de couverture plus élevés à 1 024–4 096 tokens indiquent un enjeu de contexte, mais ne justifient pas à eux seuls une extension de CodeT5-small.

## 4. Limites et intégrité de l'évaluation

- L'audit des diffs bruts est partiel, car seuls 2/61 shards train et 8/12 shards validation étaient présents dans le cache.
- Les statistiques du dataset tokenisé sont des échantillons déterministes par shard, pas un calcul exact de toutes les lignes.
- Les heuristiques de longueur des messages ne remplacent pas une revue sémantique du lien entre chaque diff et son message.
- Le script d'audit tokenisé utilisé échantillonne aussi le split test en lecture seule. Aucun fichier du test n'a été modifié, aucune prédiction ni métrique de modèle sur test n'a été calculée et aucun résultat test n'a servi à choisir une stratégie. Le test reste exclu de l'entraînement et de la sélection des modèles ; cette lecture structurelle doit néanmoins être consignée.
- Les conditions de licence/provenance demeurent un verrou : `training_authorized` reste `false`.

## 5. Prochaine action recommandée

Ne pas relancer l'entraînement et ne pas augmenter immédiatement `max_source_tokens`.

Construire un échantillon sémantique de commits bruts, stratifié entre mono-fichier, multi-fichiers et commits très longs, puis mesurer pour chaque commit si le message cible décrit réellement les modifications conservées et si chaque chunk isolé contient assez d'information pour justifier le message global. Utiliser ce diagnostic pour concevoir une supervision commit-level qui conserve le contexte sans éliminer arbitrairement la majorité des commits.


## 6. Alignement lexical entre un chunk isolé et son message global

Un second audit a mesuré, sur le même échantillonnage tokenisé, la part des termes informatifs du message cible retrouvés dans le chunk individuel. Le script reproductible est `scripts/audit_chunk_target_alignment.py` et les agrégats sont dans `reports/chunk_target_alignment_20261201.json`.

| Split / type de ligne | n | Couverture moyenne des termes cibles | Médiane | Lignes sous 25 % | Lignes sous 50 % |
|---|---:|---:|---:|---:|---:|
| Train, un chunk | 2 567 | 33,53 % | 33,33 % | 988 (38,5 %) | 1 757 (68,4 %) |
| Train, commit multi-chunk | 25 369 | 22,85 % | 20,00 % | 14 353 (56,6 %) | 21 036 (82,9 %) |
| Validation, un chunk | 551 | 40,39 % | 40,00 % | 155 (28,1 %) | 304 (55,2 %) |
| Validation, commit multi-chunk | 5 017 | 24,38 % | 20,00 % | 2 736 (54,5 %) | 4 023 (80,2 %) |

### Interprétation prudente

Les lignes issues de commits multi-chunks présentent une couverture lexicale du message global nettement plus faible que les lignes à chunk unique, sur train comme sur validation. Cela renforce l'hypothèse que le signal fourni par un chunk individuel est souvent incomplet pour prédire un message décrivant le commit entier.

Ce score est un proxy lexical rudimentaire, pas une mesure de compréhension sémantique : synonymes, reformulations et intentions implicites ne sont pas détectés. Une faible couverture ne prouve donc pas qu'une étiquette est incorrecte. Les observations portent sur des lignes échantillonnées, pas sur des commits uniques ; les commits multi-chunks sont surreprésentés. Aucun contenu de code ni message n'est enregistré dans le rapport.

### Décision mise à jour

La supervision globale répétée sur chaque chunk est désormais une hypothèse de problème étayée par deux signaux indépendants : fréquence des multi-chunks et baisse de l'ancrage lexical dans les chunks individuels. Il ne faut toutefois pas supprimer les commits longs ni changer le pipeline sur cette seule base. L'expérience suivante doit comparer, sur des commits identiques, (a) le message global supervisé sur chaque chunk, (b) une entrée commit-level quand elle tient dans le budget et (c) une représentation multi-chunks agrégée. L'évaluation doit être au niveau commit, avec budget d'entraînement comparable et validation strictement séparée.

Le split test n'a pas été lu par ce nouvel audit.
