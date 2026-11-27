# Processed dataset integrity verification

The processed Parquet manifest records each shard's filename, row count,
byte size and SHA-256 digest. The validator checks those values against
the physical files and verifies the expected Arrow schema.

Run it from the project root:

```bash
PYTHONPATH=src python scripts/validate_dataset_manifest.py \
  --dataset-dir /path/to/processed-dataset \
  --report-path /path/to/integrity-report.json
```

The report is written outside the dataset directory and contains per-split
shard counts, verified rows and any detected discrepancies. A successful
run requires:

- the manifest to be marked complete;
- every listed shard to exist and no unlisted Parquet shard to be present;
- the schema, row count, byte size and SHA-256 digest of every shard to match;
- the aggregate verified row count to equal each split's manifest total.

This check establishes file/manifest integrity. It does not establish
cross-split isolation, source-license compliance, absence of near-duplicates
or fitness for model training. Run it alongside the separate exact leakage
audit and the provenance/license review.
