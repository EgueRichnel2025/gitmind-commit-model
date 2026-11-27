# Dataset split repair strategy

**Status:** diagnosis complete for exact raw commit hashes and sampled/exact
input-signature overlaps; final split policy and clean rebuild are pending.

## Verified facts from the pinned source build

The source manifest reports zero repository-name overlaps between the
official partitions. That guarantee alone is insufficient.

### Repeated Git commit objects

The raw commit hash audit scanned all 40,263,824 examples and found:

- 8,498 raw Git commit hashes present in more than one repository.
- All 8,498 hashes are shared specifically by validation and test; none of
  these rows involve train.
- The hashes link 15 connected repository pairs (30 repositories).
- The most repeated pairs include:
  - `fledge-iot/fledge` and `foglamp/foglamp`: 2,761 shared hashes.
  - `kaola-fed/megalo` and `vuejs/vue`: 1,048.
  - `llk/scratch-gui` and `wdr-data/code4maus`: 989.
  - `elbayadm/attn2d` and `ofirpress/shortformer`: 878.
  - `camunda/camunda-modeler` and `zeebe-io/zeebe-modeler`: 787.

A Git commit object hash is global: the same object has the same identity
regardless of the repository or fork in which it appears. The previous
repository-scoped ID incorrectly treated those copies as separate commits.

**Implemented:** new dataset builds now derive `commit_id` from the normalized
raw Git object hash alone. The policy identifier
`global_git_object_hash_v1` participates in the build fingerprint. This
causes the resumable registry to deduplicate identical raw commit objects
across repositories and partitions in a new build. The existing corpus and
its commit IDs remain unchanged.

### Exact input-signature assignment

**Implemented for future builds:** the resumable registry now records a
BLAKE2b-128 fingerprint of each exact `input_ids` sequence and the first
official partition in which it appears. The official order is train,
validation, then test.

- An exact input first seen in train cannot be emitted again in validation
  or test.
- If first seen in validation, it cannot be emitted again in test.
- All target-message variants for the same input are retained together in
  the first partition where that input occurs.
- A commit with both repeated and unique chunks keeps its unique chunks.
- A commit whose every chunk was already seen in an earlier partition is
  counted and excluded from the later partition.
- The registry writes signatures in the same SQLite transaction as the
  durable split checkpoint and shard metadata.
- The policy identifier `first_official_split_wins_exact_input_v1` is part
  of the dataset build fingerprint.

This is exact-match protection, not a near-duplicate detector. The original
source partitions and any existing built dataset are unchanged.

### Exact input signatures with different target labels

The input-only repository-link audit found 3,212 exact input signatures
crossing train/evaluation boundaries and associated with multiple target
labels:

| Partitions involved | Signatures |
|---|---:|
| Train + test | 1,390 |
| Train + validation | 1,225 |
| Train + validation + test | 597 |
| **Total** | **3,212** |

Those signatures cover 3,497 repositories and 8,455 commits. Multiple target
labels for an identical input are especially important: the model can see
the same diff in training and then be judged against a different target in
validation or test.

The repository-link graph contains 47,612 edges and 158 connected components.
One component contains 3,118 repositories. A transitive grouping of every
repository connected by any exact input signature would therefore collapse
an impractically large fraction of the corpus into one family. This graph is
not a clean fork detector: generic metadata and highly reusable code can
create broad links.

## Recommended repair sequence

### 1. Global commit-object identity

- [x] Use the normalized raw Git object hash as the global commit identity.
- [x] Make the identity policy part of the dataset build fingerprint.
- [ ] Rebuild into a fresh output directory and verify raw commit hashes no
  longer occur across output partitions.

### 2. Repository-family handling

- [ ] Treat the 15 pairs linked by repeated raw commit objects as explicit
  repository-family groups.
- [ ] Measure each repository's retained examples and language distribution
  after preprocessing.
- [ ] Place each verified family wholly in one partition, or document a
  deliberate exclusion decision.
- [ ] Balance repository and example counts without splitting a family.
- [ ] Preserve the test partition as a final holdout after assignment.

These 15 pairs are strong direct evidence of shared commit history. They
should be handled separately from the much larger graph produced by
generic identical inputs.

### 3. Exact input-signature groups

- [ ] Recompute input and input-target fingerprints on the filtered corpus.
- [ ] Preserve all target variants for an identical input within a single
  partition; do not silently discard conflicting labels.
- [ ] Prevent an exact input signature from occurring in more than one
  partition.
- [ ] Record signatures moved or removed, affected examples, and resulting
  split sizes.
- [ ] Do not use naive transitive closure of the current 3,118-repository
  component as a repository-family grouping rule.
- [ ] Inspect residual cross-repository matches to distinguish copied code,
  vendor content, generated files and legitimate reusable snippets.

### 4. Final leakage verification

- [ ] Scan all three output partitions after repair.
- [ ] Assert zero cross-partition raw Git commit hashes.
- [ ] Assert zero cross-partition exact input fingerprints.
- [ ] Assert zero cross-partition exact input-target fingerprints.
- [ ] Check repository and verified family isolation.
- [ ] Report exact duplicates within each split separately from cross-split
  leakage.
- [ ] Keep a near-duplicate audit as a separate, explicitly approximate
  quality measure.

## Why the new build is not launched yet

The source corpus is 11.5 GB of Parquet. A clean rebuild is expensive and
must not be repeated until the filtering policy and duplicate-handling
strategy have been reviewed. The original corpus is preserved unchanged.
The global commit identity change is now implemented, but no clean rebuilt
dataset or leakage-free evaluation split is claimed to exist yet.

Training remains blocked by both the unresolved license/provenance review
and the outstanding exact/near-duplicate split verification.

## Scope boundary: processed-Parquet repair vs. raw-diff preprocessing

The current full-corpus repair command operates on the already-tokenized
processed Parquet dataset. It enforces repository, global commit-hash and
exact token-input isolation and regenerates stable IDs.

It does **not** re-run the F4 file-section filtering policy against the
original raw diff text. The processed Parquet schema stores token IDs and
file paths, not the complete original decoded file-diff record. Therefore
the repair output must not be described as a fresh F4-filtered rebuild.

The F4 path/metadata/binary filtering policy remains implemented in the
raw-source dataset builder, and its unit/integration tests pass. A full build
with that policy still requires the pinned raw CommitChronicle shards to be
available locally or downloadable, plus a new independent leakage audit.
The existing processed corpus and the new split-repaired copy are separate
artifacts. Neither is approved for training until all data and license gates
are cleared.
