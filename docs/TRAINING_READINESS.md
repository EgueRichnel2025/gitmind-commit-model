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

## Google Colab profile (prepared, not launched)

The runner now reads the cloud profile directly. The notebook is prepared
but has not yet been executed on a Colab GPU:

    python scripts/train_model.py --config configs/training.cloud.yaml --dataset-dir /content/drive/MyDrive/GitMind/data/commit_chronicle_f4_repaired --cache-dir /content/hf-cache --output-dir /content/drive/MyDrive/GitMind/runs/codet5-small

The cloud profile requires a CUDA runtime and fails clearly if Colab has no GPU.
Precision is selected automatically: BF16 when the selected GPU supports it,
otherwise FP16. The profile uses one DataLoader worker because the current
bounded Parquet stream does not yet implement correct multi-worker sharding.

### Colab notebook

Use notebooks/03_gitmind_codet5_colab.ipynb. It uses the dedicated rclone
remote (rather than drive.mount), restores its configuration from the Colab
secret RCLONE_CONFIG or a session upload, checks CUDA, clones the training
branch, installs dependencies without replacing Colab's PyTorch, and copies
the 10.7 GiB corpus to the temporary /content disk. It verifies the remote
copy, manifest, shard inventories and Parquet metadata. It also calculates
the full-corpus step count before presenting a locked, bounded pilot cell.

The current notebook output directory is on temporary Colab storage. A
persistent checkpoint destination must be configured and capacity-checked
before any pilot; the notebook therefore keeps PERSISTENT_OUTPUT_READY=False.
The final cell also requires separate governance and pilot-budget approvals.
The corpus license/provenance and leakage review remain unresolved, so no
training is authorized. Push notebook changes to the configured branch
before reopening it in Colab.

A full pass over tens of millions of examples is a substantial GPU-time
commitment; first measure throughput on an explicitly approved bounded pilot
and estimate total steps/cost. The notebook does not launch even that pilot.

For interruption recovery, locate the latest complete checkpoint-* directory
under the persistent output directory and pass its path using
--resume-from-checkpoint. Do not resume from best-or-final; it is an export,
not a Trainer recovery checkpoint.

This profile is technical preparation only. Dataset license/provenance,
raw F4 v3 rebuild and near-duplicate/family review remain separate gates.
No real training is authorized by these instructions.


## Mise à jour — pilotes Colab du 2026-11-30

Depuis le précédent état documentaire, des pilotes techniques sur le vrai corpus ont été exécutés dans Colab avec une Tesla T4. Le smoke test de 10 étapes a obtenu eval_loss 7,9261 ; le pilote suivant de 100 étapes, 4,7555 ; le pilote suivant de 500 étapes, 4,4660. Les checkpoints sont dans `GitMind/checkpoints/` sur Google Drive. Ces résultats sont exploratoires ; les sous-échantillons de validation ne sont pas identiques entre pilotes et les générations restent faibles (Token F1 exploratoire 0,084 sur 50 exemples, 0 sortie exacte).

Une nouvelle tentative de lecture de plusieurs shards a rencontré une déconnexion Google Drive FUSE (Errno 107) avant tout nouvel entraînement. Le pilote de 1 000 étapes n'a pas été exécuté.

Le runner du dépôt (`scripts/train_model.py` → `training/runner.py`) sait déjà lire les Parquet progressivement et reprendre depuis un checkpoint Trainer. La suite consiste à éprouver sa persistance/reprise et le staging disque Colab, puis à préparer le run complet. **Cela ne lève pas les gates de provenance/licences, near-duplicates et familles de dépôts : l'entraînement massif et la publication des poids restent non autorisés selon la gouvernance actuelle du projet.** Voir `docs/STRATEGIE_ENTRAINEMENT.md` et `docs/JOURNAL_TRAVAIL.md`.
