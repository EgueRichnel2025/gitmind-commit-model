# F4 — Full processed-corpus repair and verification

**Status:** EXACT SPLIT CHECKS PASSED

- Source dataset: /home/richnel/Projet/gitmind-commit-model-data/commit_chronicle
- Repaired dataset: /home/richnel/Projet/gitmind-commit-model-data/commit_chronicle_f4_repaired
- Original audit: /home/richnel/Projet/gitmind-commit-model-data/audit_f4_existing_processed/leakage_report.json
- Repaired audit: /home/richnel/Projet/gitmind-commit-model-data/audit_f4_repaired/leakage_report.json
- Original source Parquet files were not modified.
- Training remains unauthorized; licensing and provenance review is incomplete.

## Original processed dataset

| Split | Examples audited |
|---|---:|
| train | 29,068,229 |
| validation | 5,721,292 |
| test | 5,474,303 |

## Repaired dataset

| Split | Source examples | Retained examples | Commits | Repositories |
|---|---:|---:|---:|---:|
| train | 29,068,229 | 29,068,229 | 7,334,986 | 9,516 |
| validation | 5,721,292 | 5,718,143 | 1,488,143 | 1,210 |
| test | 5,474,303 | 5,437,674 | 1,408,500 | 1,216 |

## Independent cross-split verification

| Check | Residual overlaps |
|---|---:|
| exact_input_signatures | 0 |
| exact_input_target_signatures | 0 |
| raw_git_commit_hashes | 0 |
| repositories | 0 |

The audit checks exact token-ID equality, exact input-target equality, raw Git commit hashes,
and repository names. It does not detect semantic or near-duplicate code.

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

- Review false positives and false negatives in the preprocessing filters.
- Complete repository-revision license and provenance verification.
- Complete near-duplicate analysis and repository-family review.
- Do not train or publish model weights until the legal/data gates are cleared.
