# GitMind Commit Model — Master backlog

This backlog separates completed engineering work from remaining research,
data-governance and model-development tasks. A completed code task does not
automatically mean the dataset or model is approved for training.

## F0 — Product definition and scope

- [x] Define the task as conditional generation: Git diff → commit message.
- [x] Define the model as a specialized component of the larger GitMind
  developer workflow assistant.
- [x] Select a transformer encoder-decoder as the initial model family.
- [x] Select CodeT5-small as an initial candidate, subject to license review.
- [ ] Define supported commit-message conventions and output constraints.
- [ ] Define whether the primary output is one message or a ranked set of
  three suggestions.
- [ ] Define non-English and multilingual behavior.
- [ ] Define treatment of merge commits, revert commits and empty commits.
- [ ] Define model acceptance criteria before training begins.

## F1 — Source selection and provenance

- [x] Select CommitChronicle as the primary exploration source.
- [x] Pin the source dataset revision.
- [x] Preserve the original license field in processed records.
- [x] Exclude CommitBench from the current experiment configuration.
- [x] Record the source dataset's 'other' license declaration and its explicit original-repository-license requirement.
- [ ] Verify repository-level license evidence and provenance against the exact historical revisions.
- [ ] Decide how to treat dual-licensed, unknown, mixed and conflicting
  repository license metadata.
- [ ] Review code-hosting terms and dataset collection methodology.
- [ ] Document attribution and notice obligations.
- [ ] Determine whether trained weights may be redistributed and under which
  conditions.
- [ ] Review base checkpoint and tokenizer licenses independently.
- [ ] Complete an open-source release legal checklist.

## F2 — Data ingestion and structural preparation

- [x] Implement streaming ingestion.
- [x] Pin the source revision.
- [x] Implement resumable checkpoints.
- [x] Implement atomic Parquet shard writes.
- [x] Implement SQLite build registry.
- [x] Record shard row counts, byte sizes and SHA-256 digests.
- [x] Validate Parquet schema and row counts.
- [x] Validate repository partition assignment during construction.
- [x] Preserve source repository, hash, language, license and file metadata.
- [ ] Add a documented reproducible environment lock.
- [x] Record preliminary license metadata for installed direct dependencies.
- [ ] Generate and review a complete transitive SBOM from the pinned environment.
- [ ] Add a storage-capacity and runtime estimate before full rebuilds.

## F3 — Dataset audit and leakage diagnosis

- [x] Verify original manifest completion.
- [x] Verify shard schema/checksum report.
- [x] Verify SQLite integrity report.
- [x] Audit exact validation/test token input overlaps.
- [x] Audit exact input, input-target and raw commit hashes across all three processed splits.
- [x] Audit exact validation/test input-target overlaps.
- [x] Attribute exact chunk overlaps to shared raw commit hashes where possible.
- [x] Produce path-category diagnostics for repeated inputs.
- [ ] Audit exact input and input-target duplicates across all three splits.
- [ ] Audit raw commit hashes across train, validation and test.
- [x] Extract exact shared-Git-object repository families from the original audit.
- [ ] Complete broader organization/fork-family and copied-code analysis.
- [ ] Detect near duplicates using normalized text and similarity fingerprints.
- [ ] Distinguish copied source files, vendored dependencies and legitimate
  repeated code patterns.
- [ ] Produce a reproducible leakage report with counts and examples that do
  not expose sensitive source content.
- [x] Define zero tolerance for exact cross-split commit, input and input-target duplicates.
- [ ] Define near-duplicate thresholds after empirical calibration.

## F4 — Conservative preprocessing quality

- [x] Implement file-level filtering rules.
- [x] Preserve source files in mixed commits.
- [x] Preserve CI configuration and license/notice files.
- [x] Detect explicit binary diff placeholders.
- [x] Record removed file-section counts by category.
- [x] Version the policy in the dataset build fingerprint.
- [x] Add tests for filtering behavior and counter propagation.
- [x] Test builder-level email-section exclusion, target rejection and secret detection.
- [x] Separate credential secrets from email/public-IP personal-data handling.
- [x] Ignore reserved example/test email domains to reduce fixture false positives (F4 v3).
- [x] Remove only the personal-data-bearing file section in mixed commits.
- [x] Exclude private/test IP literals from public-IP personal-data detection.
- [ ] Review false-positive/false-negative samples from each category.
- [ ] Measure commit-level rejection rates and file-section retention rates
  on a stratified sample.
- [ ] Add explicit secret and credential scan reporting.
- [ ] Review generic generated wrappers and build scripts individually.
- [ ] Decide whether vendored source should be filtered, retained or tagged.
- [ ] Decide how to handle documentation-only and configuration-only commits.
- [ ] Review the weak-supervision impact when a mixed commit loses some files.
- [ ] Freeze policy v1 only after sample review.

## F5 — Clean corpus rebuild

- [x] Create a new output directory and keep the original processed corpus read-only.
- [x] Produce a split-repaired copy from existing processed Parquet.
- [ ] Rebuild train, validation and test from raw diffs with the versioned
  file-section preprocessing policy (source shard recovery is in progress).
- [ ] Preserve resumability and shard checksums.
- [ ] Record original rows, retained commits, rejected commits and filtered
  file sections separately.
- [x] Validate counts, schemas, checksums and registry integrity.
- [ ] Produce category-specific quality reports.
- [ ] Compare old and new corpus distributions.
- [ ] Review sampled examples from every programming language and split.
- [ ] Archive the exact configuration and source revision used.

## F6 — Leakage-free partitions

- [ ] Choose the evaluation isolation unit: repository, repository family,
  organization/fork family and/or time.
- [x] Implement global raw Git object hash as commit identity for future builds.
- [x] Extract 15 verified shared-commit repository families (30 repositories).
- [x] Add family-aware assignment to the processed-dataset repair tool.
- [ ] Verify the full family-aware rebuilt dataset independently.
- [ ] Group exact duplicate commits and chunks before splitting.
- [ ] Group exact normalized input duplicates across repositories.
- [ ] Resolve near-duplicate groups and copied-file clusters.
- [ ] Define deterministic grouping and assignment algorithms.
- [ ] Rebuild train/validation/test without overlap under the approved policy.
- [x] Verify no exact raw commit, input or input-target signatures cross splits.
- [ ] Verify no repository or grouped repository family crosses splits.
- [x] Report retained and discarded examples after de-duplication.
- [x] Freeze split manifest and checksums.
- [ ] Do not use test data for model or hyperparameter decisions.

## F7 — Tokenizer and model preparation

- [x] Verify pinned model config and tokenizer architecture/vocabulary compatibility.
- [ ] Verify checkpoint weight loading and library compatibility after PyTorch is installed.
- [x] Perform a preliminary review of the CodeT5-small model card and upstream code license.
- [x] Pin and validate the CodeT5-small config and fast tokenizer revisions.
- [ ] Download and verify model weights and install PyTorch in a suitable environment.
- [ ] Complete artifact-level checkpoint/tokenizer notice and revision review.
- [ ] Benchmark tokenizer coverage across the supported languages.
- [ ] Complete raw source sample coverage for all 20 languages.
- [x] Audit stratifié des longueurs de contexte sur diffs bruts disponibles ; couverture commit complet mesurée à 512–4096 tokens (échantillon partiel, voir `docs/AUDIT_QUALITE_SUPERVISION_20261201.md`).
- [ ] Compare 512-token inputs with longer context alternatives.
- [x] Quantify multi-file prevalence and weak-label repetition on raw train/validation samples (partial cache; see `docs/AUDIT_QUALITE_SUPERVISION_20261201.md`).
- [ ] Reassess file-aware chunking and overlap.
- [x] Measure full-commit 512-token coverage bounds on train/validation (exact single-chunk fits, definite rejects and ambiguous multi-file cases; see `docs/COMMIT_LEVEL_FIT_AUDIT.md`).
- [ ] Compare chunk-level and commit-level model quality on a common sample; resolve ambiguous multi-file coverage first.
- [x] Run a same-checkpoint paired input-context ablation on 146 validation commits (historical window vs complete commit); see `docs/RESULTATS_EVALUATION_APPARIEE.md`. This is inference-only and does not compare separately trained supervision regimes.
- [ ] Analyze the 146 paired predictions qualitatively by file count and historical-window count before changing supervision.
- [ ] Train and compare separate supervision regimes only after all data/provenance/license gates are explicitly cleared.
- [ ] Define multi-file context encoding and truncation policy using the new raw-diff coverage results.
- [ ] Measure target-message length distribution.
- [ ] Decide how to preserve commit-level context across chunks.
- [ ] Add tokenizer golden tests and reproducible tokenization checks.

## F8 — Training engineering

- [ ] Install and pin PyTorch and Transformers training dependencies.
- [ ] Validate the GPU/Colab environment and available memory.
- [ ] Implement deterministic training configuration and seed handling.
- [ ] Implement training data collator and dynamic padding.
- [ ] Implement gradient accumulation and mixed precision.
- [x] Add checkpoint recovery and interruption-safe saving (verified local Trainer resume; Drive sync pending Colab validation).
- [ ] Log training/validation losses and learning rate.
- [ ] Add experiment metadata and configuration fingerprints.
- [ ] Establish a small overfit test before large-scale training.
- [ ] Run a baseline fine-tuning experiment only after all data gates pass.

## F9 — Scientific evaluation

- [x] Build a deterministic inference/evaluation pipeline (protocol and implementation in `docs/PROTOCOLE_EVALUATION.md`).
- [x] Compute BLEU, ROUGE-L and appropriate semantic metrics (implemented; semantic metrics remain a future extension).
- [ ] Add commit-message quality review with human evaluation.
- [x] Produce exploratory paired analysis of the 146 saved predictions, separating the 36 multi-file contrasts; see `docs/ANALYSE_QUALITATIVE_APPARIEE_146.md` (automated metrics and illustrative cases, not a completed human review).
- [x] Prepare a blinded A/B review sheet for the 36 multi-file cases; condition key kept local and separate.
- [x] Reconstruct the 36 multi-file validation diffs from the six sampled Parquet shards with the pinned tokenizer; exact reconstructed commit input IDs match the local manifest for 146/146 examples. Raw diffs remain local-only.
- [x] Complete assistant-led exploratory qualitative pre-rating for all 36 pairs; see `docs/REVUE_ASSISTEE_36_DIFFS.md` (not independent human evaluation).
- [ ] Obtain independent blinded human ratings for all 36 A/B pairs before any supervision decision.
- [ ] Complete blinded human review of the 36 multi-file paired generations for relevance, specificity, factuality and repetition.
- [ ] Measure relevance, factuality, specificity and hallucination.
- [ ] Compare generated messages with conventional baselines.
- [ ] Evaluate by programming language and repository family.
- [ ] Evaluate long, multi-file and mixed-change commits.
- [ ] Evaluate robustness to generated files and noisy diffs.
- [ ] Compare single-message and top-three generation.
- [ ] Report limitations and confidence intervals.
- [x] Keep the test set out of training and model-selection metrics. A read-only structural sample was accessed by the generic processed-quality audit; no test predictions or model scores were inspected (see `docs/AUDIT_QUALITE_SUPERVISION_20261201.md`).

## F10 — Inference and GitMind integration

- [ ] Define a stable model inference interface.
- [ ] Implement model loading and device selection.
- [ ] Implement input validation and context assembly.
- [ ] Implement multi-chunk prediction aggregation.
- [ ] Implement top-three suggestions with diversity controls.
- [ ] Benchmark latency and memory footprint.
- [ ] Export a safe, versioned model artifact.
- [ ] Integrate behind a configurable provider in GitMind CLI.
- [ ] Add clear fallback behavior when the model is unavailable.
- [ ] Test on real repositories not used for training.
- [ ] Document local inference and upgrade compatibility.

## F11 — Open-source release

- [x] Select Apache-2.0 for original project source code and documentation only.
- [x] Add LICENSE, NOTICE and package license metadata.
- [ ] Verify all bundled third-party code and notices before public release.
- [x] Record a preliminary direct dependency license inventory.
- [ ] Complete release-specific transitive dependency/license notice review.
- [ ] Add contribution, conduct and security policies.
- [ ] Add reproducible setup and development instructions.
- [ ] Publish dataset preparation code without redistributing restricted data.
- [ ] Publish dataset cards and attribution references.
- [ ] Publish model cards and training/evaluation reports.
- [ ] Review weights redistribution rights.
- [ ] Add CI for lint, tests, packaging and security checks.
- [ ] Version releases and document model compatibility.
- [ ] Add issue templates and contribution workflow.

## Current phase and hard gates

**Current phase:** F4–F7 — preprocessing v3, family-aware split repair, raw source recovery, and CodeT5 preparation. See [F4–F7 status](f4_f7_status.md).

**Completed in this work session:** repository recovery, three integration
commits, file-section filtering, filtering counters, policy fingerprint,
filtering tests, and audit documentation.

**Hard gates before training:** license/provenance review complete; clean
corpus rebuilt in a new output directory; leakage-free three-way split
verified; training environment with PyTorch available. The independent exact leakage audit and shard-integrity verification are recorded in
[docs/f4_data_repair_results.md](f4_data_repair_results.md). Near-duplicate and
repository-family isolation remain open; no broader zero-leakage claim is made.

**Hard gates before model release:** scientific evaluation completed; base
checkpoint and tokenizer rights checked; model-weight redistribution review
completed.

## F6 — Reproducible leakage verification tooling

- [x] Add a read-only Parquet leakage audit CLI.
- [x] Fingerprint exact input token sequences.
- [x] Fingerprint exact input + target token sequences.
- [x] Detect raw Git commit hashes shared across splits and repositories.
- [x] Detect repository names present in multiple partitions.
- [x] Persist counts in SQLite and a JSON report.
- [x] Add synthetic Parquet tests for cross-split duplicates.
- [x] Document audit invocation and limitations.
- [x] Add a manifest validator for Parquet inventory, schema, rows, size and SHA-256.
- [x] Sample processed shards for language, license, token-length and chunk distributions.
- [x] Sample near duplicates with token shingles, SimHash/LSH and Jaccard verification.
- [x] Test manifest validation and corrupted/missing/extra shard detection.
- [x] Assign exact input signatures to the first official split during future builds.
- [x] Keep conflicting target variants for an identical input together in that split.
- [x] Persist signature assignments atomically with shard and checkpoint metadata.
- [x] Implement a streaming repair tool for existing processed Parquet data.
- [x] Regenerate global commit and example identifiers in repaired output.
- [x] Test repository, commit-hash and exact-input isolation on synthetic Parquet.
- [ ] Run the utility against the rebuilt clean corpus.
- [x] Review and repair every remaining exact cross-split overlap.
- [x] Add a sampled near-duplicate audit pass using 5-token shingles and SimHash/LSH.
- [x] Run the sampled near-duplicate audit across all 404 repaired Parquet shards.
- [ ] Complete near-duplicate/fork-family review on raw diffs and larger samples.
- [ ] Review sampled near-duplicate candidates and run a full-corpus or stronger holdout analysis.

## F8 — Cloud training preparation (no real training authorized)

- [x] Add a YAML-driven training profile loader with explicit CLI overrides.
- [x] Add a CUDA-required Colab profile with automatic BF16/FP16 selection.
- [x] Keep local CPU settings isolated for synthetic smoke tests.
- [x] Use bounded-memory Parquet streaming for train and random access for validation.
- [x] Reject unsupported multi-worker loading rather than silently duplicating or truncating data.
- [x] Add tests for Parquet streaming limits, random access and YAML validation.
- [x] Create a guarded Colab notebook with Drive paths, GPU checks and manifest validation.
- [ ] Execute the notebook on a Colab GPU runtime and validate its environment.
- [ ] Upload/verify the approved dataset manifest and persistent Drive paths.
- [x] Verify resume from a synthetic checkpoint after the latest runner changes (resumed from step 2 to step 4).
- [ ] Obtain explicit authorization and clear all data/license gates before any real fine-tuning.


## Latest supervision diagnostic — 2026-12-01

- [x] Measure lexical anchoring of global commit targets in individual chunks on stratified train/validation samples; see `docs/AUDIT_QUALITE_SUPERVISION_20261201.md` and `reports/chunk_target_alignment_20261201.json`.
- [ ] Inspect semantic alignment of sampled multi-chunk examples with their complete diffs and targets.
- [ ] Design a commit-level/multi-chunk aggregation comparison with matched commit sets and comparable training-example/token budgets.
- [ ] Evaluate candidate supervision at commit level; do not select a new strategy from lexical overlap alone.


## Supervision commit-level et collecte GitHub — 2026-12-01

- [x] Prototyper un T5 qui reçoit plusieurs chunks d'un même commit et apprend une seule cible globale ; tests unitaires forward/backward/generation réussis.
- [ ] Construire un Parquet groupé par commit à partir des shards existants ; vérifier l'intégrité et l'ordre des chunks, les cibles identiques et l'isolation des splits.
- [ ] Ajouter un batching sous budget total de tokens/chunks pour maîtriser la mémoire.
- [ ] Brancher le modèle hiérarchique dans le runner sans modifier le chemin T5 2D existant.
- [ ] Comparer baseline par chunk, commit-level fit et modèle multi-chunks sur des ensembles de commits appariés.
- [ ] Créer un collecteur GitHub filtrant merges, diff vide, messages vagues, dépôts/licences non validés et doublons ; enrichir avec contexte PR et CI quand disponible.
- [ ] Constituer un pilote GitHub de commits avec tests de régression, après vérification des licences et conditions de réutilisation.

### Correctif de performance et suivi du constructeur commit-level — 2026-12-01

- [x] Ajouter le suivi de progression natif DuckDB dans le terminal et `.progress.json`.
- [x] Réduire les tris externes répétés : agréger les champs d'un chunk dans une seule liste ordonnée de STRUCT, puis reconstruire les listes parallèles.
- [x] Ajouter un test Parquet synthétique couvrant ordre, variantes de cibles, chunks manquants et conservation des lignes.
- [x] Vérifier le constructeur et le modèle hiérarchique : 12 tests ciblés réussis.
- [x] Ajouter une surveillance disque/RAM en lecture seule.
- [x] Mesurer le nouveau constructeur sur un échantillon représentatif du train et établir un pic de stockage temporaire.
- [ ] Relancer la construction complète train puis validation uniquement après validation du préflight ; ne jamais ouvrir le split test.

### Correctif de partitionnement et préflight commit-level — 2026-12-01

- [x] Préflight train-only sur 10 shards / 968 229 lignes avec 64 buckets ; conservation exacte et 64 fichiers Parquet vérifiés (`reports/commit_level_partition_preflight_20261201.json`).
- [x] Mesurer le bucket de stress à 480 791 lignes sous la limite 2 GiB : regroupement terminé sans OOM.
- [x] Exposer les chunks imbriqués dans la colonne `input_ids` attendue par `collate_commit_chunks` et le lecteur Parquet existant.
- [x] Vérifier le lecteur multi-fichiers et la forme imbriquée sur le test synthétique ; 12 tests ciblés réussis.
- [ ] Ajouter au flux de données hiérarchique le filtrage explicite de `is_trainable=false` et le test du batching sur le vrai Parquet commit-level.
- [ ] Après validation du lecteur, construire le train puis la validation avec 64 buckets ; ne jamais ouvrir le split test.

### Intégration du flux hiérarchique dans le runner — 2026-12-01

- [x] Ajouter un lecteur commit-level qui ne retient que `is_trainable=true` sans charger le split entier en RAM.
- [x] Ajouter le lecteur streaming train et le lecteur map validation pour les Parquet groupés multi-fichiers.
- [x] Brancher le modèle hiérarchique et `collate_commit_chunks` derrière `model_mode=hierarchical` dans le runner.
- [x] Conserver le runner classique comme mode par défaut et ajouter un profil cloud hiérarchique distinct.
- [x] Tester filtrage, forme `[batch, chunks, tokens]`, cible unique, profils et chemin classique ; 28 tests ciblés réussis.
- [ ] Calibrer le budget mémoire / tokens par batch pour les commits longs sur un environnement GPU avant tout entraînement.
- [ ] Construire le train et la validation complets, vérifier manifestes, conservation et intégrité ; ne pas lire le test.
- [ ] Lever les contrôles licences/provenance avant tout entraînement réel.

### Dataset hiérarchique complet — 2026-12-01

- [x] Construire le split train en 64 partitions hashées, puis regrouper un commit par ligne ; contrôler la conservation exacte (29 068 229/29 068 229 lignes).
- [x] Construire le split validation et reprendre depuis ses 64 partitions après correction de l'isolation de `temp_directory` par connexion DuckDB ; contrôler la conservation exacte (5 718 143/5 718 143 lignes).
- [x] Vérifier l'intégrité des commits, l'ordre des chunks, les labels communs, les chunks manquants et les métadonnées ; 1 390 commits validation incomplets signalés et exclus du lecteur hiérarchique.
- [x] Vérifier le lecteur hiérarchique réel train/validation et le collateur `[batch, chunks, tokens]` ; smoke test streaming validation passé.
- [x] Écrire le manifeste final et le rapport de build `reports/commit_level_full_build_20261201.json`.
- [x] Confirmer que le split test n'a pas été lu et que le fine-tuning n'a pas démarré.
- [ ] Calibrer le budget de tokens/chunks par batch sur GPU pour contrôler la mémoire des commits longs.
- [ ] Lever les vérifications de licences/provenance avant tout entraînement réel.
