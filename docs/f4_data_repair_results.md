# F4 — Full processed-corpus repair and verification

**Status:** EXACT SPLIT CHECKS AND SHARD INTEGRITY PASSED

- Source corpus: `commit_chronicle/` (read-only).
- Repaired corpus: `commit_chronicle_f4_repaired/`.
- Independent audit: `audit_f4_repaired/leakage_report.json`.
- Physical integrity: `audit_f4_repaired/integrity_report.json`.
- Original source Parquet files were not modified.
- Training remains unauthorized pending licensing, provenance and quality reviews.

## Repaired dataset

| Split | Source examples | Retained examples | Accepted commits | Repositories | Shards verified |
|---|---:|---:|---:|---:|---:|
| train | 29,068,229 | 29,068,229 | 7,334,986 | 9,516 | 291/291 |
| validation | 5,721,292 | 5,718,143 | 1,488,143 | 1,210 | 58/58 |
| test | 5,474,303 | 5,437,674 | 1,408,500 | 1,216 | 55/55 |

**Total retained examples:** 40,224,046.
**Physical shard integrity:** PASS.

## Independent exact cross-split verification

| Check | Residual overlaps |
|---|---:|
| exact_input_signatures | 0 |
| exact_input_target_signatures | 0 |
| raw_git_commit_hashes | 0 |
| repositories | 0 |

The audit checks exact token-ID equality, exact input-target equality, raw Git commit hashes,
and normalized repository names. It does not detect semantic/near-duplicate code or
repository families such as forks and copied repositories.

## Repair exclusions

### train
- commits_without_retained_examples: 0
- cross_split_duplicate_input_examples_skipped: 0
- duplicate_commit_hashes_skipped: 0

### validation
- commits_without_retained_examples: 72
- cross_split_duplicate_input_examples_skipped: 3,149
- duplicate_commit_hashes_skipped: 0

### test
- commits_without_retained_examples: 429
- cross_split_duplicate_commit_examples_skipped: 30,829
- cross_split_duplicate_input_examples_skipped: 5,800
- duplicate_commit_examples_skipped: 30,829
- duplicate_commit_hashes_skipped: 0

## Remaining release gates

- Review false-positive/false-negative samples from every preprocessing category.
- Complete repository-revision license and provenance verification.
- Review near-duplicates, copied-file clusters and repository/fork families.
- Confirm CodeT5 checkpoint/tokenizer artifact rights and notices.
- Do not train or publish model weights until legal and data-quality gates are cleared.
