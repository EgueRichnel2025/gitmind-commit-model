# Supervision hiérarchique au niveau commit et sélection de commits GitHub

Date : 2026-12-01

## 1. Décision de conception

La stratégie actuelle `per_file_token_windows` produit plusieurs lignes pour un même commit et répète le message global sur chaque ligne. L'audit du 1er décembre montre que les termes du message sont moins souvent présents dans un chunk isolé lorsque le commit comporte plusieurs chunks.

La nouvelle hypothèse expérimentale est : **un commit = un exemple d'entraînement = une seule cible**, avec plusieurs chunks de diff comme entrée.

### Architecture proposée

1. Le prétraitement conserve l'identité du commit, ordonne ses chunks et stocke le message global une seule fois.
2. Le modèle encode chaque chunk avec le même encodeur T5 (les positions relatives repartent à zéro dans chaque chunk).
3. Les représentations cachées de tous les chunks sont concaténées, avec un masque d'attention correspondant.
4. Le décodeur T5 produit un seul message et peut faire de l'attention croisée sur l'ensemble des chunks.

L'encodeur ne fait pas d'auto-attention entre les chunks. Leur intégration se fait au niveau de l'attention croisée du décodeur. C'est volontairement plus simple qu'un nouvel encodeur hiérarchique entraîné de zéro et cela réutilise les poids CodeT5.

### Prototype livré

- Module : `src/gitmind_commit_model/training/hierarchical_t5.py`
- Modèle : `ChunkedT5ForConditionalGeneration`
- Collateur : `collate_commit_chunks`
- Génération : `generate_from_chunks`
- Tests : `tests/test_hierarchical_t5.py`

Le prototype accepte des lots de forme `[batch, chunks, tokens]`, masque les chunks de remplissage, calcule une seule loss par commit et génère une seule séquence par commit. Il conserve aussi le chemin d'entrée standard à deux dimensions pour ne pas casser les usages T5 existants.

## 2. Résultats de validation du prototype

- 4 tests ciblés réussis : collateur, forward/loss, rétropropagation, génération et compatibilité avec les entrées 2D.
- Test de forward avec une configuration T5 de taille CodeT5-small : séquences de 512 et 1 024 tokens acceptées par l'architecture.
- Un test exploratoire antérieur sur une configuration T5 réduite a aussi accepté 512, 768, 1 024, 1 536 et 2 048 tokens.
- Aucun poids CodeT5 pré-entraîné n'a été chargé dans ces tests de longueur ; ils vérifient le chemin architectural, pas les performances du checkpoint.

### Limites et précautions

- Le tokenizer CodeT5-small annonce `model_max_length=512` et le fichier de configuration contient `n_positions=512`. Le fait que l'implémentation T5 accepte 1 024 tokens ne prouve pas que le checkpoint a été pré-entraîné à cette longueur ni que cela améliore la qualité.
- Une entrée avec plusieurs chunks augmente la longueur de mémoire à laquelle le décodeur fait attention. Il faudra un batching par budget total de tokens/chunks pour contrôler la mémoire GPU.
- Il faut construire un dataset groupé par commit et vérifier que tous les chunks attendus sont présents, ordonnés, uniques et portent le même message cible.
- Les commits extrêmement longs doivent être traités sans troncature silencieuse. Il faudra fixer un budget maximal explicite et mesurer les rejets ou concevoir une agrégation en plusieurs niveaux.
- Le modèle n'est pas encore branché dans `training/runner.py`. Le pipeline de dataset n'a pas été modifié et aucun entraînement n'a été lancé.

## 3. Plan d'expérience avant tout entraînement complet

Comparer sur les mêmes commits :

A. Baseline actuelle : supervision répétée sur chaque chunk (référence existante).

B. Commit-level fit : diff complet concaténé uniquement lorsque le commit tient dans le budget.

C. Chunked T5 : tous les chunks du commit en entrée, une seule cible globale.

Conditions obligatoires :
- mêmes identifiants de commits entre les stratégies comparables ;
- séparation train/validation/test conservée, sans consulter le test pendant le développement ;
- dédoublonnage et contrôle d'intégrité des groupes ;
- budget d'entraînement comparable, rapporté en commits, chunks et tokens ;
- évaluation au niveau commit, avec loss et génération ;
- mesurer les performances par nombre de fichiers, nombre de chunks et longueur totale ;
- ne pas conclure à partir de la seule loss ou d'un seul échantillon.

## 4. Découverte de commits GitHub de bonne qualité

La recherche GitHub permet de chercher des commits par dépôt, langage et texte. Le classement "best match" de GitHub n'est pas un classement de qualité pédagogique. Il faut récupérer le diff et appliquer nos propres critères.

### Critères de sélection proposés

1. Commit non-merge, avec diff disponible.
2. Message décrivant un changement concret et cohérent avec le diff.
3. Modification de code réelle, et idéalement test de régression associé.
4. Petit ou moyen périmètre, ou diff assez structuré pour être expliqué.
5. Message non générique (éviter `update`, `fix stuff`, `changes`).
6. Dépôt maintenu, historique et contexte de PR vérifiables.
7. Licence du dépôt et droits de réutilisation vérifiés avant toute incorporation.
8. Exclure secrets, données personnelles, fichiers générés massifs, commits purement mécaniques et doublons/forks.

La présence de tests dans le diff est un signal utile, mais ne prouve pas que les tests CI ont réussi. Quand disponible, récupérer aussi les statuts CI et le contexte de la PR.

### Échantillon de commits GitHub examinés

Les diffs suivants ont été récupérés et inspectés via l'API GitHub le 1er décembre 2026 :

| Dépôt | Commit | Message | Signal de qualité |
|---|---|---|---|
| `pallets/flask` | `de8429ff` | Fix IPv6 session transactions | Correction ciblée dans `testing.py` + test de régression IPv6. |
| `pytest-dev/pytest` | `f8229198` | fix(rewrite): skip assertion rewriting in class bodies | Changement AST expliqué, tests de régression Enum/classes et note de changelog ; diff multi-fichiers plus long. |
| `django/django` | `c88b304c` | Fixed CVE-2026-77050 -- Prevented memory exhaustion in get_supported_language_variant(). | Problème de sécurité précis, déplacement de la validation avant le cache, tests et notes de version. |
| `pydantic/pydantic` | `28737932` | Fix quadratic behavior of to_snake() on long uppercase sequences | Correction algorithmique très ciblée ; le diff récupéré est minuscule, à compléter par le contexte PR/tests. |

Liens directs :
- https://github.com/pallets/flask/commit/de8429ffda8cfb54db175529e2bae72a24e1fa7e
- https://github.com/pytest-dev/pytest/commit/f8229198459edd2083b38436fce6ba54eb30d826
- https://github.com/django/django/commit/c88b304cc2d90fc37d3bd1f5f3829706fa6c13bc
- https://github.com/pydantic/pydantic/commit/287379323250d4eea6e122189a129ae3313f8d0b

Cet échantillon est une preuve de faisabilité de la recherche, pas encore un dataset d'entraînement ni un classement définitif. Les licences de chaque dépôt, les conditions de réutilisation et les métadonnées CI/PR doivent être contrôlées avant toute ingestion.

## 5. Prochaine étape technique

Créer un constructeur Parquet groupé à partir des shards déjà prétraités :
- grouper toutes les lignes par `commit_id` ;
- trier par `chunk_index` ;
- vérifier `chunk_count`, indices sans doublon et cible identique ;
- écrire une ligne par commit : `input_ids: list[list[int]]`, `labels: list[int]` et métadonnées ;
- préserver train et validation sans croisement ;
- produire un rapport de commits complets, incomplets, incohérents et de budgets de tokens.

Ensuite seulement, intégrer le modèle au runner et effectuer un pilote court sur un petit échantillon train/validation.
