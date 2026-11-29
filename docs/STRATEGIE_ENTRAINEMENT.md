# Stratégie d'entraînement complète — GitMind Commit Model

**Mise à jour : 2026-11-30**  
**Dépôt :** `/home/richnel/Projet/gitmind-commit-model`  
**Branche :** `phase/f4-data-preprocessing`  
**Checkpoint de code :** `b4cc840`  
**Statut :** pipeline existant à consolider ; entraînement complet non lancé.

## 1. Pourquoi des pilotes avant l'entraînement complet ?

Les petits pilotes n'étaient pas l'objectif final. Ils ont servi à réduire le risque technique avant d'engager des millions d'étapes GPU : vérifier le GPU, le chargement du tokenizer et du modèle, la lecture Parquet, la rétropropagation, l'évaluation, la génération et la sauvegarde.

Ces contrôles ont maintenant confirmé que le parcours de fine-tuning fonctionne sur une Tesla T4. Il n'est pas utile de multiplier les pilotes très courts. La suite doit porter sur la fiabilisation du pipeline complet : lecture bornée en mémoire, reprise après interruption, persistance des checkpoints et suivi des métriques.

## 2. Résultats des pilotes Colab réalisés

Dataset utilisé : `commit_chronicle_f4_repaired`, monté depuis Google Drive sous `/content/drive/MyDrive/GitMind/data/commit_chronicle_f4_repaired`.

| Étape | Échantillon / durée | Résultat observé |
|---|---|---|
| Smoke test | 10 étapes | entraînement et sauvegarde OK ; eval_loss = 7,9261 |
| Pilote court | 100 étapes supplémentaires depuis le checkpoint smoke-test | eval_loss = 4,7555 ; 32 exemples de validation |
| Pilote intermédiaire | 500 étapes supplémentaires depuis le checkpoint précédent ; 4 096 train / 512 validation | eval_loss = 4,4660 ; sauvegarde Drive réussie |
| Tentative suivante | chargement de nouveaux shards pour un pilote de 1 000 étapes | arrêt avant entraînement : Google Drive FUSE a renvoyé Errno 107 |

Les checkpoints sont dans Google Drive :
- `GitMind/checkpoints/smoke-test`
- `GitMind/checkpoints/pilot-100-steps`
- `GitMind/checkpoints/pilot-500-steps`

### Comparaison de génération

Sur les mêmes 50 exemples de validation, la comparaison diagnostique a donné :
- CodeT5-small original : Token F1 simplifié = 0,0063 ; 0 correspondance exacte sur 50.
- checkpoint GitMind à 500 étapes : Token F1 simplifié = 0,084 ; 0 correspondance exacte sur 50.

Le score utilisé est un recouvrement de mots séparés par espaces, et non une métrique standardisée BLEU/ROUGE ou une évaluation humaine. Le résultat indique un signal d'apprentissage, mais la génération reste insuffisante. Il ne justifie pas à lui seul le passage à l'échelle.

**Précaution :** les eval_loss du pilote de 100 et de 500 étapes ne sont pas strictement comparables, car leurs échantillons de validation diffèrent. Les pilotes sont des validations techniques, pas une expérience scientifique finale.

## 3. Taille connue du dataset

Inventaire observé dans Colab et confirmé par la documentation d'intégrité locale :

| Partition | Shards | Exemples retenus | Taille approximative |
|---|---:|---:|---:|
| train | 291 | 29 068 229 | 7,71 Gio |
| validation | 58 | 5 718 143 | 1,54 Gio |
| test | 55 | 5 437 674 | 1,45 Gio |
| **Total** | **404** | **40 224 046** | **10,70 Gio** |

Le test doit rester fermé pendant l'entraînement et le réglage des hyperparamètres.

Avec le profil cloud actuel (batch par GPU = 4, accumulation = 4), le batch effectif théorique sur une T4 est 16. Cela représente environ 1 816 765 étapes d'optimisation par époque de train, soit environ 5 450 295 étapes pour trois époques. Ce calcul est indicatif : le temps réel dépendra du débit Parquet, du padding, des checkpoints, de la mémoire GPU et des interruptions Colab.

Les 500 étapes du pilote ont pris environ 3 min 04 s sur un petit échantillon déjà chargé en mémoire. Il serait trompeur d'extrapoler directement cette vitesse au corpus complet lu depuis Google Drive.

## 4. Pipeline technique à utiliser

Le dépôt contient déjà un runner :
- entrée CLI : `scripts/train_model.py` ;
- logique : `src/gitmind_commit_model/training/runner.py` ;
- lecture bornée Parquet : `src/gitmind_commit_model/training/parquet_data.py` ;
- profil cloud : `configs/training.cloud.yaml`.

Le runner utilise un flux Parquet pour train, un accès par groupes de lignes pour validation, un buffer de mélange borné, le padding dynamique, la précision mixte automatique (BF16 si pris en charge, sinon FP16), le gradient checkpointing et les checkpoints Hugging Face Trainer. Il accepte `--resume-from-checkpoint`. Le test n'est pas chargé par le runner.

Avant le lancement complet, vérifier et éprouver les points suivants :

1. **Préflight immuable** : chemin exact, manifeste, inventaire de 291/58/55 shards, nombre de lignes et empreintes ; aucun rebuild ni transfert vers Drive sans demande.
2. **Stockage de travail Colab** : mesurer l'espace disponible. Si les lectures directes depuis Drive restent instables, préparer une copie locale séquentielle de train et validation uniquement, puis vérifier les fichiers copiés. Ne jamais copier/charger tout le corpus en RAM.
3. **Reprise** : lancer avec un répertoire de sortie persistant et valider une vraie reprise depuis un dossier `checkpoint-*`. Ne pas confondre `best-or-final` (export) et un checkpoint Trainer reprenable.
4. **Persistance** : les checkpoints doivent être copiés vers Drive après une sauvegarde complète, puis leur présence et leur taille vérifiées. Prévoir une procédure de reprise si la session Colab disparaît.
5. **Évaluation** : évaluer sur validation à intervalles réguliers ; garder test fermé jusqu'à la sélection finale.
6. **Métriques** : consigner loss, temps/étape, exemples/s, mémoire GPU, étape globale, LR et génération sur un jeu fixe de validation.
7. **Arrêt sûr** : ne démarrer aucune session longue si la destination persistante, l'espace disque ou la reprise n'ont pas été vérifiés.

Ne pas créer une deuxième implémentation ad hoc tant que le runner du dépôt peut être consolidé et validé.

## 5. Gates de données et de gouvernance

La documentation existante indique que :
- les contrôles exacts inter-partitions et l'intégrité physique des 404 shards de `commit_chronicle_f4_repaired` ont passé ;
- le contrôle near-duplicates reste un audit d'échantillon, pas une certification exhaustive ;
- l'analyse des familles/forks de dépôts n'est pas clôturée ;
- le rebuild brut avec la politique F4 v3 n'a pas été réalisé car des shards sources restaient à récupérer ;
- la revue des licences/provenances des dépôts sources, du dataset CommitChronicle et des artefacts CodeT5 reste ouverte.

En conséquence, **l'entraînement massif et la publication des poids restent bloqués dans la gouvernance du projet** tant que ces gates n'ont pas été revues et que la décision n'a pas été consignée. Cette restriction est distincte de la faisabilité technique démontrée par les pilotes. Voir `docs/f4_data_repair_results.md`, `docs/f4_f7_status.md` et `docs/license_review.md`.

## 6. Décision actuelle

- Ne plus multiplier les smoke tests de quelques dizaines d'étapes.
- Consolider et tester la reprise/persistance du runner existant.
- Préparer le lancement complet, les métriques et la procédure de récupération.
- Ne pas lancer les millions d'étapes avant fermeture explicite des gates de données et de provenance.
- Ne jamais modifier les données sources ni le checkpoint de base ; les sorties d'expérience restent dans un répertoire séparé.

## Références internes

- `docs/TRAINING_READINESS.md`
- `docs/experiment_log.md`
- `docs/f4_data_repair_results.md`
- `docs/f4_f7_status.md`
- `docs/license_review.md`
- `src/gitmind_commit_model/training/runner.py`
- `src/gitmind_commit_model/training/parquet_data.py`


## Historique — ancien notebook Colab avec rclone

L'inspection initiale avait révélé que l'ancienne version du notebook restaurait rclone et copiait le corpus complet de Drive vers `/content`. Cette procédure avait déjà provoqué une déconnexion Colab. Elle a été remplacée le 2026-11-30 par le montage Google Drive natif, l'accès direct au dataset et la préparation des chemins de checkpoints locaux/persistants. Le notebook actuel n'exécute toujours aucun entraînement.

La synchronisation des checkpoints est maintenant intégrée au runner et validée sur un Trainer synthétique local. Le débit et le comportement du stockage Google Drive réel restent à éprouver dans Colab avant tout run long.


## Mise à jour — checkpoints persistants et reprise (2026-11-30)

Le runner utilise désormais `PersistentCheckpointCallback` (`training/checkpointing.py`) lorsque `--persistent-checkpoint-dir` est fourni. Après chaque sauvegarde complète du Trainer, le callback copie le dossier `checkpoint-N` vers un dossier temporaire sur le stockage persistant, compare les tailles et SHA-256 de tous les fichiers, écrit un marqueur d'intégrité, puis publie le dossier par renommage. Deux checkpoints complets récents sont conservés. Le précédent n'est pas supprimé avant la validation du nouveau.

La reprise depuis un checkpoint persistant exige le marqueur `_GITMIND_COMPLETE.json` et une correspondance exacte des empreintes. Le checkpoint est ensuite recopié vers le stockage de travail local et revérifié avant de passer au Trainer. Le runner exige les poids, `optimizer.pt`, `scheduler.pt`, `rng_state.pth` et `trainer_state.json` pour publier un checkpoint reprenable.

Validation locale avec l'environnement `.venv-training` (Python 3.13.18, PyTorch 2.15.0 CPU, Transformers 4.57.6, Accelerate 1.16.0) : **20 tests réussis**, dont un entraînement synthétique réel de deux étapes, une reprise depuis le checkpoint persistant à l'étape 2, puis une progression à l'étape 3. Les fichiers de données réels et les anciens checkpoints Colab n'ont pas été touchés. La copie vers le Drive réel reste à éprouver dans Colab.

Commande préparée (non lancée) :

```bash
python scripts/train_model.py --config configs/training.cloud.yaml \
  --dataset-dir /content/drive/MyDrive/GitMind/data/commit_chronicle_f4_repaired \
  --cache-dir /content/hf-cache \
  --output-dir /content/gitmind-runs/codet5-small \
  --persistent-checkpoint-dir /content/drive/MyDrive/GitMind/checkpoints/codet5-small-full-run
```

La préparation technique ne lève pas les blocages de gouvernance : l'entraînement massif reste interdit tant que les revues de provenance/licences, de near-duplicates et de familles de dépôts ne sont pas clôturées.


## 7. Protocole d'évaluation préparé

Le protocole détaillé est maintenant consigné dans `docs/PROTOCOLE_EVALUATION.md`. Il impose un échantillon fixe de 1 000 indices de validation tirés avec une graine déclarée, réutilisé sans changement pour la baseline et les checkpoints candidats. La comparaison de génération utilise beam search déterministe (5 beams, top-1, maximum 128 nouveaux tokens) et rapporte Exact Match normalisé, Token Precision/Recall/F1, ROUGE-L, SacreBLEU, validation loss et une évaluation humaine aveugle sur 100 cas. Les différences doivent être appariées et accompagnées d'intervalles bootstrap à 95 %. Le test reste fermé jusqu'au gel du modèle.

Le schéma Parquet actuel ne fournit que `input_ids` et `labels` ; les analyses par langage et famille de dépôts sont donc conditionnées à la disponibilité de métadonnées fiables. Le protocole est documentaire : le script d'évaluation, les tests synthétiques et la génération de l'échantillon de référence restent à implémenter. Cela ne constitue ni une évaluation réelle ni une levée des gates de gouvernance.
