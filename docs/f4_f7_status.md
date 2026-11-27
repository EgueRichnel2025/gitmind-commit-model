# GitMind Commit Model — F4 to F7 status

**Checkpoint:** 2026-11-27  
**Branch:** `phase/f4-data-preprocessing`  
**Training authorization:** false

## F4 — Preprocessing quality

### Implemented

- File-level filtering for binary files/placeholders, lockfiles, OS/IDE
  metadata, generated files and configured vendor/build directories.
- Mixed commits retain meaningful source sections.
- Credential patterns are checked across the complete commit before any
  file-level filtering; matched values are never written to logs.
- Personal-data indicators in file sections remove only the affected section;
  indicators in the target commit message reject the example.
- Reserved example/test email domains are ignored to reduce fixture
  false positives. Current policy fingerprint: `f4-file-filtering-v3`.
- Builder integration tests cover email-section exclusion, target rejection
  and credential detection.

### Quality evidence

- 85 automated tests passed; Ruff lint and format checks passed.
- Processed Parquet sample: 38,784 examples across all 404 shards; 19
  languages were observed.
- No sampled source exceeded 512 tokens and no sampled target exceeded 128.
- Mean source length was about 327/328/320 tokens and mean target length
  about 17/19/17 for train/validation/test.
- About 34–36% of sample rows had source length >=500 tokens.
- A separate raw-diff sample covered only cached validation/test source
  shards (3,840 rows across 15 languages). It identified private-key and
  personal-data indicators, but is incomplete: train source shards and four
  validation shards were not locally available during that sample.
- Policy v3 has not yet been applied to a new raw-diff corpus. The processed
  Parquet quality sample is not a substitute for raw-diff false-positive
  review.

## F5 — Clean raw corpus rebuild

### Available

- A separate exact-deduplicated processed copy exists at
  `commit_chronicle_f4_repaired` (40,224,046 examples).
- A separate family-aware processed repair is running at
  `commit_chronicle_f4_family_repaired`.
- The raw-diff builder and v3 preprocessing are implemented.

### Blocker

The pinned CommitChronicle raw source has 61 train shards and 4 validation
shards that were not cached. A six-worker classic HTTP recovery process is
running with byte/row/row-group verification. Some shard blobs are partially
downloaded, but no source shard has yet been reported as fully verified.
Therefore the F4 v3 raw-diff rebuild has not started.

## F6 — Leakage and split quality

### Exact-match checks

The processed exact-repair audit confirmed:

- zero cross-split exact input signatures;
- zero cross-split exact input-target signatures;
- zero cross-split raw Git commit hashes;
- zero repository-name overlaps;
- 404/404 shards pass SHA-256, schema, row-count and byte-size checks.

### Repository families

- 8,498 shared raw Git commit hashes linked 15 families (30 repositories).
- All these links crossed validation/test.
- Recommended assignment: keep all members of each family in validation,
  the earliest official split represented.
- The family-aware repair is running; last checked it had read 4.0 million
  of 29.1 million train examples. Validation/test and independent family
  audit are pending.

### Near duplicates

- A stratified sample of 9,688 examples was checked using 5-token shingles,
  64-bit SimHash/LSH and exact shingle Jaccard verification.
- 700,794 distinct candidate pairs were generated; 19 had SimHash Hamming
  distance <=12; zero also met Jaccard >=0.85.
- This is sample evidence only. It does not clear near duplicates or copied
  code across the full corpus.

## F7 — Model and tokenizer preparation

### Validated

- Candidate: `Salesforce/codet5-small`.
- Pinned model revision:
  `b1ee9570c289f21b5922b9c768a1ce12957bf968`.
- Pinned dataset revision:
  `5fd076e67b812a9f3d1999e5e40f71715f84bb51`.
- Architecture: `T5ForConditionalGeneration`, d_model 512, d_ff 2048,
  6 encoder layers, 6 decoder layers, 8 heads, max positions 512.
- Tokenizer: `RobertaTokenizerFast`, 32,100 vocabulary, max length 512.
- Tokenizer special-token encode/decode smoke test passed.
- Local config/tokenizer SHA-256 checksums saved in
  `model_artifact_manifest.json`.

### Remaining blockers

- Model weights are not cached.
- PyTorch is not installed in the project environment.
- Local MX550 has 2 GB VRAM; full fine-tuning should use a suitable remote GPU.
- Checkpoint/tokenizer rights and notices remain under review.
- No model training has been launched.

## Next gates

1. Finish and verify source shard recovery.
2. Complete raw-diff sample review; inspect false-positive/false-negative cases.
3. Build a new v3 raw-diff dataset into a fresh directory.
4. Run independent exact audit and physical shard-integrity validation.
5. Complete family-aware repair/audit and expand near-duplicate review.
6. Resolve source-repository, CommitChronicle and CodeT5 artifact licensing.
7. Only then prepare PyTorch/cloud GPU training and begin F8.

**No training-ready dataset or legally cleared model artifact is claimed.**
