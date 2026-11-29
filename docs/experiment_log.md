# Experiment log

## 2026-11-27 — F4 preprocessing and repository recovery

### Repository recovery

- Located the more recent source tree in
  `/home/richnel/Projet/gitmind-commit-model-runtime`.
- Located source data and audit artifacts in
  `/home/richnel/Projet/gitmind-commit-model-data`.
- Recovered the project into the public GitHub repository clone at
  `/home/richnel/Projet/gitmind-commit-model`.
- Preserved the original runtime and source corpus; neither was overwritten.
- Created branch `phase/f4-data-preprocessing`.

### Baseline integration commits

- `c5510d3` — reuse encoded chunk token IDs.
- `750cf7b` — preserve official source partitions and repository isolation.
- `8493a7b` — add resumable Parquet dataset pipeline.

### Filtering implementation

- Added explicit file-section classification and conservative filtering.
- Added mixed-commit preservation and rename-aware path handling.
- Kept sensitive-content scanning before the filtering operation.
- Added filtering counters to the persistent build state and split manifest.
- Added the policy version to dataset metadata so it participates in the
  build fingerprint.
- Added unit and integration tests for lockfiles, OS/IDE metadata, binary
  extensions, binary diff markers, generated files, mixed commits, renames,
  license/notice preservation, and dataset-builder accounting.

### Validation

- Baseline suite before filtering: 32 tests passed.
- After filtering and integration: 41 tests passed.
- Ruff lint: passed.
- Ruff format check: passed.
- Test runs require `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` in this Linux
  environment because a globally installed ROS pytest plugin imports a
  missing `osrf_pycommon` dependency.

### Decisions and restrictions

- The original 40,263,824-example corpus remains untouched.
- No new full corpus build has been run yet.
- Model training has not started.
- Training remains blocked by unresolved license/provenance review and
  validation/test leakage.
- The local environment has no installed PyTorch package, so it is not ready
  for model training yet.

## 2026-11-27 — Commit identity and split repair analysis

### New findings

- Confirmed that all 8,498 duplicate raw Git commit hashes in the original
  corpus occur between validation and test, across 15 repository pairs.
- Confirmed 3,212 exact input signatures with multiple target labels cross
  the train/evaluation boundary: 1,390 train+test, 1,225 train+validation
  and 597 across all three partitions.
- The exact-input repository graph contains one component of 3,118 repos;
  this is not safe to interpret as one fork family because generic identical
  inputs can connect unrelated repositories.

### Implementation

- Changed future commit IDs to be global over the raw Git object hash rather
  than scoped by repository.
- Added `global_git_object_hash_v1` to the dataset build fingerprint.
- Added tests for deterministic identity, hash normalization and chunk IDs.
- Documented the family-aware and exact-input split repair sequence.

### Validation

- 47 tests passed.
- Ruff lint and formatting checks passed.
- No dataset rebuild or training run was started.

## 2026-11-27 — Reproducible exact leakage audit utility

### Implementation

- Added a read-only Parquet audit CLI for exact input, input-target, raw Git
  commit hash and repository overlaps across train/validation/test.
- Used BLAKE2b-128 over canonical little-endian int32 token sequences.
- Used SQLite-backed aggregation and Arrow batch iteration to bound memory.
- Added synthetic Parquet tests, including cross-repository commit hashes and
  input-only duplicates with conflicting labels.
- Documented usage and the limits of exact-match auditing.

### Validation

- 52 tests passed.
- Ruff lint passed.
- Ruff formatting check passed.
- CLI help was exercised successfully.
- No full-corpus audit or dataset rebuild was started.

## 2026-11-27 — Prevent exact input leakage during dataset construction

### Implementation

- Added a global BLAKE2b-128 input signature over canonical int32 token IDs.
- Added a SQLite registry mapping each exact input signature to its first
  official split.
- Enforced train -> validation -> test precedence during each durable flush.
- Kept all target variants for an identical input together in the first
  partition; later partitions drop only the repeated examples.
- Preserved unique chunks from partially overlapping commits.
- Counted fully excluded commits and skipped examples in split rejection
  metadata and the dataset manifest.
- Added the policy to the dataset fingerprint to force a fresh output build.

### Validation

- 59 tests passed.
- Ruff lint and formatting passed.
- The original 19 GB source-data directory remains unchanged.
- The next clean processed dataset has not yet been built.

## 2026-11-27 — Preliminary source and checkpoint license review

### Findings

- The upstream CommitChronicle dataset page declares "other", not a single
  permissive dataset license.
- Its card requires users to comply with the original licenses of collected
  repository code and relevant attribution clauses.
- The CodeT5-small Hugging Face model card declares Apache-2.0 metadata;
  the upstream Salesforce CodeT5 source repository identifies its code
  license as BSD-3-Clause. These artifacts must be reviewed separately.
- Repository-level license labels are not proof of file-level rights across
  every historical commit.

### Decisions

- Keep raw/processed corpus redistribution blocked.
- Keep training and fine-tuned-weight publication blocked pending provenance,
  notice, privacy and legal review.
- Permit only a preliminary source-code and audit-tool release review after
  selecting this repository's own license.

### References

- https://huggingface.co/datasets/JetBrains-Research/commit-chronicle
- https://huggingface.co/Salesforce/codet5-small
- https://github.com/salesforce/CodeT5

## 2026-11-27 — Apply Apache-2.0 to original project code

- Added the official Apache-2.0 license text as LICENSE.
- Added NOTICE to state that the license covers original source code and
  documentation only.
- Declared the license file in package metadata.
- Explicitly excluded CommitChronicle data, third-party code, base
  checkpoints, tokenizers and trained weights from this project's license.
- Third-party dependency and copied-code notice review remains open.

## 2026-11-27 — Processed dataset repair utility

### Implementation

- Added a streaming Parquet-to-Parquet repair command for existing processed
  datasets.
- Added first-split repository assignment and global raw Git commit-hash
  deduplication.
- Added exact input-signature isolation while retaining all target variants
  in the first split where an input occurs.
- Recomputed global commit IDs and stable example IDs.
- Added repair manifest and report output; original source Parquet is never
  modified.
- Added synthetic integration tests that run the exact leakage auditor on
  repaired output.

### Validation

- 61 tests passed.
- Ruff lint and formatting passed.
- Repair CLI help passed when invoked with PYTHONPATH=src.
- The full-corpus audit of the original processed dataset is running
  separately. The repaired full corpus has not yet been built.
- Training remains disabled.

### License review follow-up (official pages checked 2026-11-27)

- The CommitChronicle Hub page displays license "other"; its card states
  the original repository licenses and attribution conditions govern the
  collected code.
- The CodeT5-small Hub page displays Apache-2.0 metadata, but its model card
  says the original releasing team did not write that card.
- The Salesforce/CodeT5 source repository declares BSD-3-Clause for source
  code, includes additional responsible-use language, and was archived on
  2026-06-25.
- The checkpoint metadata, upstream source license, model use language and
  tokenizer notices remain separate review items. No legal clearance is
  inferred from the Hub badge alone.

### Scope clarification — processed split repair

The full-corpus operation now running reads the existing tokenized Parquet
dataset. It repairs repository, global commit-hash and exact token-input
overlap and regenerates IDs. It does not rerun the raw-diff/file-section
filtering policy, because the processed Parquet records do not retain the
complete original diff text. A separate raw-source rebuild with the F4
filtering policy is still required when the pinned original source shards
are available.

## 2026-11-27 — Preliminary direct dependency license inventory

- Inspected installed distribution metadata for direct runtime, experiment
  and development dependencies.
- PyYAML, pytest and Ruff report MIT metadata.
- datasets, PyArrow, huggingface-hub, Transformers, Tokenizers and
  SentencePiece report Apache-2.0/Apache metadata or the Apache classifier.
- PyTorch is not installed in the current environment.
- Added docs/dependency_license_inventory.md.
- This is not a transitive SBOM and does not replace exact release-license
  verification.

## 2026-11-27 — Physical Parquet manifest validator

- Added a separate validator for dataset manifest completeness, split
  inventory, unexpected/missing shards, Arrow schemas, row counts, byte sizes
  and SHA-256 digests.
- Added tests for a valid dataset, corrupted shard bytes, missing/extra
  shards, and report-path safety.
- A corruption test confirmed the validator records size/hash mismatches
  before attempting to parse an unreadable Parquet footer.
- Targeted tests: 4 passed; Ruff lint and format checks passed.
- The full 404-shard F4 repaired dataset validation will be run after the
  independent cross-split audit completes.

## 2026-11-27 — Full F4 repair, independent leakage audit and shard verification

- Repaired the existing processed Parquet corpus into a separate output tree;
  the original source corpus remained read-only.
- Independently audited exact input IDs, input-target pairs, raw Git commit
  hashes and normalized repository names across train/validation/test.
- Verified every repaired shard against the manifest: schema, rows, bytes and
  SHA-256; checked the repair SQLite registry with PRAGMA quick_check.
- Final counts and residual overlaps are recorded in
  docs/f4_data_repair_results.md.
- This evidence does not cover near-duplicates, repository families,
  source-license clearance or checkpoint/tokenizer redistribution rights.
- Model training remains unauthorized until all legal and data-quality gates
  are resolved.

## 2026-11-27 — F4 sensitive-content policy refinement

- Separated credential detection from personal-data indicators.
- Added secret patterns for GitHub, GitLab, AWS, Slack, Google API, Stripe,
  npm, PyPI, bearer credentials and private keys.
- Credential findings reject the entire commit and record category names
  only; matched values are not retained.
- Emails and globally routable IPv4 addresses in file sections now exclude
  only the affected section; commits with personal data in their target
  message are rejected.
- Private/loopback/reserved/documentation IPv4 literals are not flagged as
  public personal IP addresses.
- Updated policy version to f4-file-filtering-v2.
- Added unit tests for targeted section retention and secret families.

## 2026-11-27 — F7 pinned model/tokenizer validation

- Pinned Salesforce/codet5-small to revision
  b1ee9570c289f21b5922b9c768a1ce12957bf968.
- Pinned CommitChronicle to revision
  5fd076e67b812a9f3d1999e5e40f71715f84bb51.
- Confirmed T5ForConditionalGeneration, 32,100 vocabulary, d_model 512,
  d_ff 2,048, 6 encoder and decoder layers, 8 attention heads and 512
  configured positions.
- Confirmed RobertaTokenizerFast, 32,100 vocabulary, max length 512,
  special tokens and a real encode/decode smoke test.
- Added scripts/validate_model_assets.py and SHA-256 manifest
  model_artifact_manifest.json.
- Unit coverage verifies architecture, vocabulary and maximum sequence
  length checks.
- PyTorch and checkpoint weights are still absent; training is not ready.
- Local MX550 reports 2 GB VRAM; full fine-tuning should be planned on a
  suitable remote GPU.

## 2026-11-27 — Family-aware split strategy and sample audit

- Extracted 15 repository families (30 repos) connected by 8,498 identical
  raw Git commit objects across validation/test.
- Recommended placing every family wholly in validation, the earliest
  official split represented by those family members.
- Added family-aware assignment to scripts/repair_processed_dataset.py and
  a synthetic integration test.
- Ran a partial stratified preprocessing audit across cached validation/test
  raw shards: 3,840 rows, 15 programming languages. Train was unavailable,
  and four validation shards were missing; this is not a complete audit.
- Started a separate full family-aware repair output and resumed raw-source
  shard recovery through the classic HTTP transport.
- Training remains unauthorized.

## 2026-11-27 — Processed-data quality sample and near-duplicate audit

- Sampled all 404 repaired Parquet shards: 38,784 examples across train,
  validation and test, covering 19 programming languages.
- Sampled source lengths had max 512 and no values over 512; sampled target
  lengths had max 120 and no values over 128.
- Around one third of sampled source windows were at least 500 tokens,
  supporting a future context-length experiment but not changing the 512-token
  baseline before evaluation.
- Added an LSH/SimHash plus 5-token shingle Jaccard near-duplicate audit.
  Initial 7-bit SimHash threshold produced no verified candidates; its
  threshold was increased to 12 bits for a calibrated second pass.
- Added builder-level tests that verify email-bearing sections are excluded,
  target messages containing personal data are rejected, and credentials
  remain fatal even when located in a file type otherwise filtered.
- Training configuration explicitly states that authorization remains false.

## 2026-11-27 — F4/F6 additional quality and similarity checks

### Processed-corpus quality sample

- Sampled 38,784 examples across 291 train, 58 validation and 55 test shards.
- Observed 19 languages across the three partitions.
- Sampled source lengths: mean 327/328/320, median 319/323/304,
  max 512 tokens for train/validation/test respectively.
- Sampled target lengths: mean 17/19/17, medians 12/13/12, max 120/111/119.
- No sampled source exceeded 512 tokens and no sampled target exceeded 128.
- Approximately 34–36% of sampled source chunks were at least 500 tokens.
- These are sample estimates from the first batch of selected row groups,
  not exact corpus-wide distributions.

### Near-duplicate screening

- Sampled 9,688 examples across the 404 repaired shards.
- Generated 700,794 distinct cross-split candidate pairs using 64-bit
  SimHash LSH over 5-token shingles.
- Nineteen candidates were within 12 SimHash bits; none also met the 0.85
  shingle-Jaccard threshold.
- No verified near-duplicate pair was found in this sample. This is not a
  full-corpus near-duplicate clearance; the sample and LSH method can miss
  related code. Larger review remains open.

## 2026-11-27 — F4 v3 reserved-email false-positive reduction

- Reserved IANA example/test email domains are no longer treated as personal
  email addresses during section/target filtering.
- Real-looking non-reserved email addresses remain flagged.
- Added tests for example.com/.org, .test, .invalid and a non-reserved domain.
- Bumped preprocessing fingerprint policy to f4-file-filtering-v3.
- A fresh raw dataset build is required for this policy change to take effect.

## 2026-11-27 — F4–F7 status consolidation

- Consolidated implemented work, exact audit results, processed quality sample,
  near-duplicate sample, family-aware repair progress, raw shard recovery and
  CodeT5 readiness in docs/f4_f7_status.md.
- Updated policy to f4-file-filtering-v3 to ignore reserved example/test
  email domains; this requires a new raw-diff build.
- Final validation at this checkpoint: 85 tests passed; Ruff and formatting
  passed.
- Raw source recovery and family-aware processed repair remain active
  processes. No raw v3 rebuild, training run or model-weight publication is
  claimed.

## 2026-11-29 — Colab training profile integration (no real training)

### Implementation
- Connected the cloud/local YAML profiles to the actual training CLI.
- Added a CUDA-required Colab profile with automatic BF16/FP16 selection and
  explicit GPU capability checks.
- Added configurable batch, optimizer, warmup, checkpointing and logging
  settings; command-line overrides take precedence over YAML.
- Kept DataLoader workers at zero and made unsupported multi-worker use fail
  clearly rather than risk incorrect sample partitioning.
- Fixed the bounded Parquet stream so small sample limits stop reading early.
- Added a Colab setup and persistent Drive/checkpoint recovery guide.
- Added synthetic tests for Parquet streaming, map access and config validation.

### Restrictions
- No real CommitChronicle training was started.
- The current repaired corpus is not automatically approved for training;
  raw F4 v3 rebuild, near-duplicate/family review and provenance/licensing
  gates remain open.
- Added `notebooks/03_gitmind_codet5_colab.ipynb` with GPU/manifest checks
  and a two-flag launch lock.
- Verified synthetic checkpoint recovery from global_step 2 to global_step 4
  on CPU; the final model and Trainer state were written.
- Ruff, formatting, diff checks and all 92 tests pass after the changes.
- Actual Colab GPU execution and data/license clearance remain open.


## 2026-11-30 — Pilotes techniques Colab et stratégie de passage à l'échelle

- Une Tesla T4 (14,56 Gio annoncés) a été utilisée dans Colab.
- Le corpus `commit_chronicle_f4_repaired` monté depuis Drive expose 291 train, 58 validation et 55 test shards ; le train compte 29 068 229 exemples et la validation 5 718 143.
- Le tokenizer corrigé localement dans la session Colab charge CodeT5-small à la révision épinglée ; les séquences Parquet se décodent et respectent les IDs spéciaux attendus.
- Smoke test : 10 étapes, eval_loss 7,9261.
- Pilote séquentiel : 100 étapes supplémentaires, eval_loss 4,7555.
- Pilote suivant : 500 étapes supplémentaires, 4 096 exemples train / 512 validation, eval_loss 4,4660.
- Checkpoints enregistrés sur Drive dans `GitMind/checkpoints/smoke-test`, `pilot-100-steps` et `pilot-500-steps`.
- Comparaison de génération sur 50 exemples communs : Token F1 simplifié 0,0063 pour CodeT5 original et 0,084 pour le checkpoint GitMind ; 0 sortie exacte sur 50 pour chaque modèle. Métrique exploratoire seulement.
- La validation loss des pilotes de 100 et 500 étapes ne doit pas être comparée directement : leurs sous-échantillons de validation sont différents.
- La tentative de pilote 1 000 étapes a échoué lors de la lecture Drive (FUSE Errno 107) avant l'entraînement.
- Le dépôt contient déjà un runner reprenable basé sur `ParquetStream` et `Seq2SeqTrainer`. La prochaine tâche est de consolider la persistance/reprise et le staging local, pas de réécrire le pipeline.
- Les gates de provenance/licences, near-duplicates et familles de dépôts restent ouvertes ; l'entraînement massif reste non autorisé selon la configuration et la documentation du projet.
- Voir `docs/STRATEGIE_ENTRAINEMENT.md` et `docs/JOURNAL_TRAVAIL.md`.
