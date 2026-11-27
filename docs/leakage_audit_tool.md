# Exact dataset leakage audit

The read-only audit utility checks the processed Parquet dataset across the
three official splits. It uses SQLite-backed aggregation so that exact
fingerprints and repository/hash locations are not all held in RAM.

## Requirements

Install the experiment extra in the project environment:

```bash
python -m pip install -e ".[experiment,dev]"
```

## Run

The output directory must be new and outside the dataset directory. The
utility refuses to overwrite an existing audit database.

```bash
python scripts/audit_dataset_leakage.py \
  --dataset-dir /path/to/processed-dataset \
  --output-dir /path/to/audit-output
```

Optional controls:

- `--batch-size 8192`: rows read from Parquet per Arrow batch.
- `--flush-every 50000`: fingerprint rows accumulated before SQLite flush.

The utility expects these directories and columns:

- `train/*.parquet`
- `validation/*.parquet`
- `test/*.parquet`
- `repository`, `commit_hash`, `input_ids`, `labels`

## Outputs

- `leakage_audit.sqlite3`: exact per-split signature/location counts.
- `leakage_report.json`: split sizes and cross-split overlap summaries.

The report separately checks:

1. Exact input token sequences (same diff input, regardless of target).
2. Exact input + target token sequences.
3. Raw Git commit hashes, including copies found in multiple repositories.
4. Repository names assigned to more than one split.

Fingerprints use BLAKE2b-128 over canonical little-endian signed int32 token
sequences. The utility is read-only with respect to source Parquet files.
Audit output is written only to the requested external directory.

## Limitations

This is an exact-match audit. It does not detect semantically equivalent
diffs, near-duplicate code, renamed files, or paraphrased commit messages.
Repository-name isolation is not proof of repository-family isolation.
Review these signals separately before authorizing model training.

The tool does not repair a dataset or move examples between partitions. A
zero-overlap report is a necessary gate, not by itself a complete data
quality or licensing approval.

## Repair an existing processed dataset

The repair command reads the existing processed Parquet shards and writes a
new dataset to a separate output directory. It never edits the source data.
It processes train, validation and test in that order and applies:

1. repository first-split assignment;
2. global raw Git commit-hash deduplication;
3. exact input-token signature assignment to the first split;
4. retention of all target variants for an exact input in that first split;
5. regeneration of global commit IDs and stable example IDs.

Run from the repository root:

```bash
PYTHONPATH=src python scripts/repair_processed_dataset.py \
  --source-dir /path/to/processed-dataset \
  --output-dir /path/to/processed-dataset-f4-repaired
```

The output directory must be new and outside the source directory. The
command creates a repair registry, a manifest and a repair report alongside
the three Parquet partitions.

Then audit the new output independently:

```bash
python scripts/audit_dataset_leakage.py \
  --dataset-dir /path/to/processed-dataset-f4-repaired \
  --output-dir /path/to/f4-repaired-audit
```

A successful repair is not automatic training approval. The exact audit must
confirm zero cross-split raw commit hashes, exact input signatures,
input-target signatures and repository overlaps. Near-duplicate analysis,
source provenance and license review remain separate gates.

When running from a checkout with an editable install pointing to another
clone, set PYTHONPATH=src or reinstall the current checkout with
python -m pip install -e '.[experiment,dev]'.
