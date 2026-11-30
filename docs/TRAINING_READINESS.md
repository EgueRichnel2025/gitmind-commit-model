# Training readiness — GitMind Commit Model

## Prepared components

- Seq2Seq fine-tuning runner reading pre-tokenized Parquet with Arrow memory mapping.
- Dynamic padding, ignored label padding, deterministic seeds, evaluation, best-checkpoint selection, safetensors and resume support.
- CPU fallback for low-VRAM devices and CUDA mixed precision/gradient checkpointing for suitable GPUs.
- Synthetic isolated CPU smoke test; it does not consume the research corpus.
- Local CPU and cloud GPU resource profiles.

## Synthetic smoke test

After installing the training dependencies and caching the pinned model:

    python scripts/smoke_train.py --revision b1ee9570c289f21b5922b9c768a1ce12957bf968 --cache-dir /path/to/hf-cache

To verify checkpoint recovery, pass a persistent --work-dir and a synthetic
checkpoint path using --resume-from-checkpoint.

## Real experiment (not launched)

    python scripts/train_model.py --dataset-dir /path/to/approved-dataset --revision b1ee9570c289f21b5922b9c768a1ce12957bf968 --cache-dir /path/to/hf-cache --output-dir artifacts/runs/codet5-small

Resume with --resume-from-checkpoint PATH. The test split is never loaded by the training runner.

## Hardware

The local MX550 has 2 GB VRAM; use the CPU profile locally. Full fine-tuning of the complete corpus is intended for a cloud GPU with at least 16 GB VRAM (24 GB preferred). The Parquet data is memory-mapped; it is not copied wholesale into RAM.

## Data format

Each Parquet row must contain input_ids and labels as integer sequences. Train and validation directories must contain verified Parquet shards. Validate the manifest and audit the exact dataset path before any real experiment.

## Governance

Technical smoke tests use synthetic data. Source dataset provenance, source repository licenses and model checkpoint terms remain separate release-review items. No public redistribution rights are inferred from this training code.

## Download and validate the exact base checkpoint

    python scripts/prepare_model_assets.py --revision b1ee9570c289f21b5922b9c768a1ce12957bf968 --cache-dir /path/to/hf-cache

This downloads the pinned snapshot, loads the full weights, checks the
tokenizer/embedding dimensions and performs a short generation smoke test.
It writes a local SHA-256 inventory. It does not fine-tune the model.

## Google Colab profile — préparation technique uniquement

Le notebook `notebooks/03_gitmind_codet5_colab.ipynb` utilise désormais le montage natif Google Drive. Il vérifie le manifeste et les inventaires des shards sans copier le dataset complet dans `/content`. Il prépare un répertoire de travail temporaire et un répertoire persistant pour les checkpoints.

Commande de lancement préparée (à ne pas exécuter avant levée explicite des gates de gouvernance) :

    python scripts/train_model.py --config configs/training.cloud.yaml --dataset-dir /content/drive/MyDrive/GitMind/data/commit_chronicle_f4_repaired --cache-dir /content/hf-cache --output-dir /content/gitmind-runs/codet5-small --persistent-checkpoint-dir /content/drive/MyDrive/GitMind/checkpoints/codet5-small-full-run

Le runner écrit les checkpoints Trainer complets sur le disque local, puis un callback les copie vers Drive après la sauvegarde. La copie est effectuée dans un dossier temporaire, vérifiée par tailles et SHA-256, marquée `_GITMIND_COMPLETE.json`, puis publiée par renommage. Les deux derniers checkpoints complets sont conservés. Les fichiers modèle, optimiseur, scheduler, RNG et état Trainer sont obligatoires.

À la reprise, fournir le chemin d'un `checkpoint-N` persistant. Le runner vérifie le marqueur et tous les SHA-256, recopie le checkpoint dans le répertoire de travail local, revérifie la copie et reprend depuis celle-ci. Un checkpoint incomplet ou altéré est refusé. Ne pas reprendre depuis `best-or-final`, qui est un export et non un checkpoint de reprise.

Les tests synthétiques vérifient le callback, l'intégrité et une vraie reprise du Trainer Transformers 4.57.6 depuis une copie persistante. La synchronisation et la reprise synthétiques ont été validées sur le Google Drive réel dans Colab. Le débit et la capacité pour les checkpoints CodeT5 volumineux restent à éprouver.

**Aucun entraînement réel n'est autorisé par cette préparation.** Les contrôles de provenance/licences, near-duplicates et familles de dépôts restent ouverts. Le notebook n'exécute pas la commande de lancement.

## Mise à jour — pilotes Colab du 2026-11-30

Depuis le précédent état documentaire, des pilotes techniques sur le vrai corpus ont été exécutés dans Colab avec une Tesla T4. Le smoke test de 10 étapes a obtenu eval_loss 7,9261 ; le pilote suivant de 100 étapes, 4,7555 ; le pilote suivant de 500 étapes, 4,4660. Les checkpoints sont dans `GitMind/checkpoints/` sur Google Drive. Ces résultats sont exploratoires ; les sous-échantillons de validation ne sont pas identiques entre pilotes et les générations restent faibles (Token F1 exploratoire 0,084 sur 50 exemples, 0 sortie exacte).

Une nouvelle tentative de lecture de plusieurs shards a rencontré une déconnexion Google Drive FUSE (Errno 107) avant tout nouvel entraînement. Le pilote de 1 000 étapes n'a pas été exécuté.

Le runner du dépôt (`scripts/train_model.py` → `training/runner.py`) sait lire les Parquet progressivement et reprendre depuis un checkpoint Trainer. La persistance/reprise synthétique est maintenant validée sur le Google Drive réellement monté dans Colab. La suite porte sur la stratégie d'évaluation, les limites de staging et la mesure du coût/volume des checkpoints réels, sans lancer de run massif. **Cela ne lève pas les gates de provenance/licences, near-duplicates et familles de dépôts : l'entraînement massif et la publication des poids restent non autorisés selon la gouvernance actuelle du projet.** Voir `docs/STRATEGIE_ENTRAINEMENT.md` et `docs/JOURNAL_TRAVAIL.md`.


## Test du stockage persistant — 2026-11-30

Le script `scripts/colab_checkpoint_smoke.py` et une cellule dédiée du notebook réalisent un test synthétique d'aller-retour : sauvegarde d'un mini-T5 sur le stockage persistant, vérification SHA-256, restauration locale, reprise Trainer et nouvelle sauvegarde. Le test complet a réussi localement sur un dossier temporaire simulant le stockage persistant. **Le test a également réussi dans Colab sur le Google Drive réellement monté** (`returncode=0`). Le cycle synthétique sauvegarde → contrôle SHA-256 → restauration locale → reprise Trainer → nouvelle sauvegarde est donc validé sur Drive. Cela ne prouve pas encore le débit ni la capacité de stockage pour des checkpoints CodeT5 volumineux.


## Protocole d'évaluation préparé — 2026-11-30

Le protocole de référence est `docs/PROTOCOLE_EVALUATION.md`. Il fixe un échantillon validation déterministe de 1 000 lignes (indices à figer et empreintes à consigner), la comparaison appariée CodeT5 original/checkpoint, les paramètres de génération, Exact Match normalisé, Token Precision/Recall/F1, ROUGE-L, SacreBLEU, validation loss et une revue humaine aveugle. Le test reste verrouillé jusqu'à la sélection finale. Le schéma Parquet ne contient actuellement que `input_ids` et `labels` : aucune analyse par langage ou famille ne doit être revendiquée sans métadonnées fiables. Le protocole est défini, mais son implémentation et sa validation synthétique restent à faire ; aucune évaluation réelle ou finale n'est déclarée. Les gates de gouvernance restent ouvertes.

## Pipeline d'évaluation — première implémentation

Le pipeline logiciel initial est disponible (`scripts/evaluate_model.py`, `evaluation_sample.py`, `evaluation/metrics.py`). Les tests unitaires synthétiques passent et un smoke test CLI a créé un échantillon sur un petit Parquet artificiel sans ouvrir le dossier `test`. La comparaison sur les poids CodeT5/checkpoint et les 1 000 exemples du vrai Drive n'a pas encore été exécutée. La revue humaine aveugle reste à implémenter. Le résultat de ces tests synthétiques ne constitue pas une validation de performance du modèle.

La commande `--verify-sample` permet de contrôler sur Colab le fichier d'indices produit sur Drive avant de charger les modèles. Elle vérifie la partition, les indices et les métadonnées de validation sans charger de modèle.

Le notebook contient une comparaison rapide sur trois exemples entre CodeT5 original et le checkpoint détecté dans `GitMind/checkpoints/pilot-500-steps`. Le rapport est conservé sur Drive ; cet échantillon réduit valide le chemin d'inférence et ne constitue pas une mesure de performance.
