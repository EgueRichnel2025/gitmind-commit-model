# Protocole d'évaluation — GitMind Commit Model

**Version :** 1.0 — 2026-11-30  
**Statut :** protocole préparatoire ; aucune évaluation finale ni aucun entraînement massif autorisé.

## 1. Principes non négociables

- La partition `test` reste inaccessible pendant le développement, les pilotes, le choix des hyperparamètres et la sélection du checkpoint.
- Toute comparaison entre modèles utilise exactement les mêmes exemples, dans le même ordre, avec les mêmes entrées tokenisées et les mêmes paramètres de génération.
- Le jeu d'évaluation est figé et identifié par les indices de lignes de `validation`, la graine, la révision du dataset/manifest et les empreintes des fichiers concernés.
- Aucun exemple ne doit être choisi en fonction des sorties ou des scores du modèle.
- Les résultats exploratoires déjà consignés (50 exemples, Token F1 simplifié) ne sont pas des résultats de référence.

## 2. Jeux d'évaluation

### Validation de développement

- Construire une fois un échantillon déterministe de **1 000 indices distincts** tirés uniformément dans toute la partition `validation` avec `random.Random(20261130)`.
- Trier les indices après tirage et enregistrer la liste exacte dans `artifacts/evaluation/validation_indices_seed_20261130.json`.
- Enregistrer également : nombre total de lignes, chemin logique du dataset, SHA-256 de `manifest.json`, inventaire des shards utilisés, graine, date et version du protocole.
- Réutiliser strictement cette liste pour CodeT5 original et tous les checkpoints candidats. Ne jamais recréer l'échantillon entre deux modèles.
- Si l'accès complet au split n'est pas possible, le signaler ; ne pas substituer silencieusement les premiers N exemples.

### Test final verrouillé

- Aucun accès pendant l'entraînement, le réglage, la comparaison de checkpoints ou l'itération sur les prompts/paramètres.
- Une seule évaluation finale après gel du modèle, du tokenizer, de la configuration et du code d'inférence.
- Toute consultation du test doit être inscrite au journal. Après consultation, toute modification guidée par les résultats impose un nouveau jeu de test indépendant pour revendiquer une mesure finale non biaisée.

## 3. Modèles et génération

Comparer au minimum :
1. CodeT5-small original à la révision épinglée `b1ee9570c289f21b5922b9c768a1ce12957bf968` ;
2. checkpoint GitMind candidat sélectionné uniquement sur validation.

Paramètres de génération communs, alignés sur `configs/model.yaml` :
- `num_beams=5` ;
- `num_return_sequences=1` pour les métriques principales ;
- `max_new_tokens=128` ;
- `do_sample=False` ;
- même tokenizer, même prétraitement et même stratégie de décodage ;
- enregistrer les paramètres réellement utilisés avec chaque résultat.

Une expérience top-3 peut être rapportée séparément ; elle ne remplace pas la comparaison top-1 et ne doit pas mélanger les métriques des deux modes.

## 4. Métriques automatiques

Rapporter les scores corpus et leur moyenne par exemple, sans se limiter à un seul indicateur :

- **Exact Match normalisé** : proportion de prédictions égales à la référence après normalisation documentée (trim, espaces consécutifs réduits, casse conservée dans le score principal). Ajouter une variante insensible à la casse à titre secondaire.
- **Token Precision / Recall / F1** : calcul sur tokens de mots, avec multiensembles pour respecter les répétitions ; préciser la tokenisation et agréger micro et macro.
- **ROUGE-L F1** : F1 basé sur la plus longue sous-séquence commune, calculé sur les tokens de mots.
- **SacreBLEU** : score corpus avec version de la bibliothèque et signature complète consignées ; ne pas le calculer sur des phrases concaténées ou avec une tokenisation non déclarée.
- **Validation loss** : calculée sur le même échantillon fixe, avec le même batch/padding et le même traitement des labels `-100`. Elle mesure la prédiction token par token et ne remplace pas l'évaluation de génération.

Aucune métrique n'est une mesure suffisante de la qualité d'un message de commit. Les métriques lexicales peuvent pénaliser des formulations différentes mais correctes et récompenser des mots communs sans pertinence.

## 5. Évaluation humaine

Sur un sous-ensemble fixe de 100 exemples de validation tirés du jeu de 1 000 (même sous-ensemble pour tous les modèles), présenter les sorties anonymisées et mélangées, sans révéler le modèle.

Noter séparément sur une échelle 1–5 :
- pertinence par rapport au diff ;
- exactitude/factualité (aucun changement inventé) ;
- spécificité et utilité ;
- clarté et concision.

Ajouter un verdict binaire « hallucination/invention substantielle ». Prévoir deux évaluateurs si possible, conserver les désaccords et rapporter l'accord inter-évaluateurs. Ne pas forcer une préférence si les deux sorties sont équivalentes ou toutes deux mauvaises.

## 6. Analyses d'erreurs et robustesse

Pour chaque exemple, conserver diff tokenisé/décodé disponible, référence, prédiction, identifiant/indice et scores. Examiner manuellement les erreurs : message vide, trop générique, incorrect, répétitif, fuite de détails sensibles, mauvaise portée ou changement inventé.

Les analyses par langage, famille de dépôt, taille du diff, nombre de fichiers et type de changement ne seront revendiquées que si les métadonnées correspondantes sont disponibles et fiables. Le schéma Parquet d'entraînement ne contient actuellement que `input_ids` et `labels` : ne pas prétendre à une analyse par langage/famille à partir de ces seules colonnes. La représentativité du découpage en chunks doit aussi être prise en compte : plusieurs chunks d'un même commit peuvent répéter le même message cible.

## 7. Incertitude et rapport

- Rapporter le nombre d'exemples, les scores, la moyenne et la dispersion.
- Calculer des intervalles de confiance à 95 % par bootstrap apparié sur les exemples (10 000 réplications, graine fixée), pour les différences candidat − baseline.
- Garder les mêmes exemples appariés pour toutes les comparaisons.
- Publier un tableau des paramètres, révisions, empreintes, temps d'inférence, matériel, métriques et limites.
- Ne pas présenter une amélioration sur un petit échantillon comme une preuve de généralisation.

## 8. Conditions préalables à l'exécution

Avant toute évaluation de modèle réelle : vérifier l'intégrité du dataset et figer le manifeste ; confirmer que l'échantillon ne traverse pas les frontières de fuite connues ; vérifier les droits d'accès aux données et artefacts ; valider le script d'évaluation sur des données synthétiques ; vérifier le stockage et la sauvegarde des prédictions. L'évaluation de validation peut être préparée sans ouvrir `test`.

**État au 2026-11-30 :** protocole défini, mais l'audit near-duplicates, l'analyse des familles/forks et les revues de provenance/licences restent ouverts. Aucun run massif, aucune évaluation finale sur test et aucune publication de poids ne sont autorisés.

## 9. Pipeline logiciel

Le pipeline est implémenté dans :
- `src/gitmind_commit_model/evaluation_sample.py` : inspection du seul dossier `validation`, tirage reproductible et vérification du manifeste/inventaire ;
- `src/gitmind_commit_model/evaluation/metrics.py` : métriques lexicales et bootstrap apparié ;
- `scripts/evaluate_model.py` : génération, loss, comparaison baseline/candidat et export JSON.

Créer l'échantillon (depuis la racine du dépôt, avec les dépendances `experiment` installées) :

```bash
python scripts/evaluate_model.py \\
  --dataset-dir /chemin/vers/commit_chronicle_f4_repaired \\
  --create-sample --sample-size 1000 --seed 20261130 \\
  --sample-file artifacts/evaluation/validation_indices_seed_20261130.json
```

Comparer ensuite un checkpoint, en réutilisant exactement ce fichier :

```bash
python scripts/evaluate_model.py \\
  --dataset-dir /chemin/vers/commit_chronicle_f4_repaired \\
  --sample-file artifacts/evaluation/validation_indices_seed_20261130.json \\
  --model /chemin/vers/checkpoint-candidat \\
  --cache-dir /chemin/vers/cache \\
  --output artifacts/evaluation/comparison.json
```

La commande charge CodeT5-small à la révision épinglée comme baseline et le checkpoint candidat. `--max-examples N` est réservé aux essais de fumée et marque explicitement le rapport comme non final. Les sorties détaillées par exemple permettent une revue humaine, mais le formulaire/flux d'annotation aveugle n'est pas encore implémenté. Le script ne prend aucun argument de split et le chargeur refuse tout échantillon qui n'est pas explicitement marqué `validation`.

Les tests synthétiques couvrent les métriques, le bootstrap, le tirage déterministe, l'intégrité de l'inventaire et le refus d'un échantillon `test`. Ils ne remplacent pas un test de bout en bout avec le vrai corpus et les vrais poids.


Vérifier ensuite le fichier créé avant toute comparaison :

```bash
python scripts/evaluate_model.py \\n  --dataset-dir /chemin/vers/commit_chronicle_f4_repaired \\n  --verify-sample \\n  --sample-file artifacts/evaluation/validation_indices_seed_20261130.json
```

Cette vérification confirme l'appartenance à `validation`, la taille, l'ordre/l'unicité/les bornes des indices, le SHA-256 du manifeste et l'inventaire des shards (noms et tailles). Elle ne charge aucun modèle et n'ouvre pas le contenu du split `test`.


Avant la première inférence, inspecter les répertoires pilotes sur Drive et identifier un dossier chargeable par `from_pretrained` (présence de `config.json` et de poids). Le premier test de génération devra être limité à un petit nombre d'exemples et au checkpoint pilote existant ; ne pas lancer d'emblée l'évaluation complète de 1 000 exemples sur un runtime CPU.


### Smoke test d'inférence sur le pilote 500 étapes

Le notebook repère automatiquement un dossier Hugging Face chargeable dans `GitMind/checkpoints/pilot-500-steps`, puis exécute le script sur un sous-échantillon aléatoire de 50 indices tirés du fichier de validation figé avec la graine du protocole : batch 1, génération déterministe, cinq beams, 128 nouveaux tokens maximum. Le rapport est écrit dans `GitMind/evaluation/comparison_pilot500_50.json`. Ce test vérifie le chemin de génération ; n=50 reste un diagnostic intermédiaire et ne constitue pas une évaluation finale.


Les sous-échantillons demandés avec `--max-examples` sont tirés aléatoirement (graine déclarée) parmi les indices du jeu figé, puis triés pour stabiliser l'ordre d'inférence. On ne prend jamais simplement le préfixe des indices triés, ce qui introduirait un biais de position dans la partition. Le rapport enregistre la liste exacte des indices évalués et la méthode de sélection.


### Premier résultat exploratoire (n=3)

Le premier smoke d'inférence a donné une validation loss de 10,7526 pour la baseline et 5,5777 pour le candidat, un Token F1 micro de 0,0119 contre 0,0816 et un ROUGE-L macro de 0 contre 0,0267. Exact Match est resté nul. Les sorties candidates observées étaient souvent des fragments ou des libellés isolés, pas encore des messages de commit adéquats. Les IC bootstrap appariés sur trois cas sont trop instables pour conclure (IC95 % Token F1 [-0,0274 ; 0,1429]). En outre, le numéro d'étape Trainer n'a pas été retrouvé dans les métadonnées du dossier, bien que son chemin soit `pilot-500-steps`. Le prochain lot de 50 exemples doit être tiré aléatoirement du jeu figé ; le smoke n=3 est conservé uniquement comme preuve de fonctionnement du pipeline.
