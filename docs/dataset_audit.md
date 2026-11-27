# Dataset audit — CommitChronicle

**Source:** `JetBrains-Research/commit-chronicle`  
**Pinned revision:** `5fd076e67b812a9f3d1999e5e40f71715f84bb51`  
**Audit artifacts:** local `gitmind-commit-model-data/commit_chronicle` and
`gitmind-commit-model-data/audit_work` directories.  
**Important:** the raw source corpus has not been modified.

## Structural build results

The local manifest reports a complete build with 2,141 Parquet shards and
40,263,824 tokenized examples:

| Split | Source rows examined | Accepted commits | Examples | Shards |
|---|---:|---:|---:|---:|
| Train | 7,659,458 | 7,334,986 | 29,068,229 | 1,532 |
| Validation | 1,554,042 | 1,488,215 | 5,721,292 | 311 |
| Test | 1,486,267 | 1,417,427 | 5,474,303 | 298 |
| **Total** | **10,699,767** | **10,240,628** | **40,263,824** | **2,141** |

The structural audit reports that all expected shards were read and their
schemas and SHA-256 checksums verified. SQLite `quick_check` was reported as
`ok`; no structural errors were recorded. The repository assignment registry
reported zero repository-level partition overlaps.

These checks establish file/manifest consistency, not training suitability.

## Duplicate and leakage findings

A verified tokenized scan of validation and test covered 11,195,595 examples
across 609 shards:

- 33,209 exact input-token signatures occur in both validation and test.
- Those signatures account for 69,300 example occurrences.
- 31,820 exact input-and-target signatures occur in both partitions,
  accounting for 63,640 occurrences.
- 8,498 raw commit hashes are shared between validation and test.
- 30,636 exact chunk pairs were attributed to the same raw commit.
- A further 1,184 exact input-target pairs were not attributed to a shared
  raw commit hash; they involve 906 commit hashes across 80 repositories.

These are exact token-sequence fingerprints. They do not measure all semantic
or near-duplicate overlap. Shared dependency files, wrapper files, copied
files, and related repositories may contribute to the residual matches.

## Cross-repository commit and input overlap

A raw Git hash scan across all three partitions found 8,498 commit object
hashes occurring in more than one repository. Every one of these hashes
crosses validation and test only; no raw-hash overlap with train was found
in this scan. The affected hashes connect 15 repository pairs (30
repositories). The five largest pairs share 2,761, 1,048, 989, 878 and 787
commit hashes respectively.

A separate exact-input audit found 3,212 input signatures with multiple
target-label variants across the train/evaluation boundary: 1,390 occur in
train and test, 1,225 in train and validation, and 597 in all three splits.
They involve 3,497 repositories and 8,455 commits. A graph built from these
input links has one component of 3,118 repositories, showing why generic
identical inputs must not automatically be treated as proof of a single
repository family.

The repair strategy is recorded in
[split repair strategy](split_repair_strategy.md). The build pipeline now
uses the global Git object hash for commit identity in future builds; this
does not retroactively alter the original corpus.

## Path-category overlap audit

The full-corpus path-category audit mapped 16,944 examples with duplicated
input signatures to file-path categories:

| Category | Examples |
|---|---:|
| Binary or OS metadata | 3,631 |
| CI metadata | 291 |
| Generated wrapper or build bootstrap | 3,341 |
| Git or hook metadata | 396 |
| IDE metadata | 1,032 |
| License or notice text | 1,484 |
| Lockfile or generated dependency metadata | 2,867 |
| Source or other | 3,902 |

The classifier is path-based. The audit explicitly warns that binary
placeholder status should be confirmed from decoded diff content before
exclusion. The preprocessing policy therefore applies file-level rules and
preserves substantive files in mixed commits rather than rejecting a commit
on path labels alone.

## Current decisions

1. Preserve the original corpus and audit artifacts as immutable evidence.
2. Keep training disabled.
3. Apply conservative, versioned file-section filtering in a separate build.
4. Investigate exact cross-split raw commit and token-level overlap before
   producing final evaluation partitions.
5. Extend duplicate analysis to train/validation/test, including near
   duplicates and related repositories.
6. Resolve data-source license and provenance questions before training or
   model-weight release.

## Reproducibility note

Counts above are copied from the local manifest and audit JSON reports
generated for the pinned dataset revision. They are not a claim that a clean,
leakage-free training dataset has already been produced.

## Prospective split protections in the builder

The next dataset build includes two additional cross-split protections:
global raw Git commit identity and first-official-split assignment for exact
input token signatures. Exact input target variants are retained together
in their first partition; repeated inputs are not emitted into later
partitions. The registry commits input signatures transactionally with
split progress. These protections do not retroactively clean the original
source corpus or any previously generated Parquet output. Run the leakage
audit on the rebuilt output before authorizing training.
