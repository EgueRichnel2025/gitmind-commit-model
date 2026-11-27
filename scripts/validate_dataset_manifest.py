"""Verify processed Parquet shards against a dataset manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from gitmind_commit_model.data.dataset_builder import EXAMPLE_SCHEMA

SPLITS = ("train", "validation", "test")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_dataset_manifest(
    dataset_dir: Path,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Validate completeness, shard inventory, schema, row counts and digests."""
    root = dataset_dir.expanduser().resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("complete") is not True:
        raise ValueError("Dataset manifest is not marked complete.")

    manifest_splits = manifest.get("splits")
    if not isinstance(manifest_splits, dict):
        raise ValueError("Manifest does not contain split metadata.")

    missing_splits = [split for split in SPLITS if split not in manifest_splits]
    if missing_splits:
        raise ValueError(f"Manifest is missing split(s): {missing_splits}")

    split_reports: dict[str, dict[str, Any]] = {}
    issues: list[dict[str, str]] = []

    for split in SPLITS:
        split_dir = root / split
        split_manifest = manifest_splits[split]
        shard_entries = split_manifest.get("shards")
        if not split_dir.is_dir():
            issues.append({"split": split, "issue": "missing_split_directory"})
            split_reports[split] = {
                "manifest_shards": len(shard_entries or []),
                "verified_shards": 0,
                "rows_verified": 0,
            }
            continue
        if not isinstance(shard_entries, list):
            issues.append({"split": split, "issue": "invalid_shards_manifest"})
            split_reports[split] = {
                "manifest_shards": 0,
                "verified_shards": 0,
                "rows_verified": 0,
            }
            continue

        expected_names = {str(item.get("filename") or "") for item in shard_entries}
        actual_names = {path.name for path in split_dir.glob("*.parquet") if path.is_file()}
        for extra in sorted(actual_names - expected_names):
            issues.append({"split": split, "issue": f"unexpected_shard:{extra}"})
        for missing in sorted(expected_names - actual_names):
            issues.append({"split": split, "issue": f"missing_shard:{missing}"})

        rows_verified = 0
        verified_shards = 0
        for entry in shard_entries:
            filename = str(entry.get("filename") or "")
            if not filename or Path(filename).name != filename:
                issues.append({"split": split, "issue": f"invalid_shard_filename:{filename}"})
                continue

            shard_path = split_dir / filename
            if not shard_path.is_file():
                continue

            expected_rows = int(entry.get("rows", -1))
            expected_bytes = int(entry.get("bytes", -1))
            expected_digest = str(entry.get("sha256") or "")
            actual_bytes = shard_path.stat().st_size
            actual_digest = sha256_file(shard_path)
            if actual_bytes != expected_bytes:
                issues.append({"split": split, "issue": f"byte_size_mismatch:{filename}"})
            if actual_digest != expected_digest:
                issues.append({"split": split, "issue": f"sha256_mismatch:{filename}"})

            try:
                parquet = pq.ParquetFile(shard_path)
                actual_rows = parquet.metadata.num_rows
                actual_schema_matches = parquet.schema_arrow.equals(
                    EXAMPLE_SCHEMA,
                    check_metadata=False,
                )
            except Exception as error:  # noqa: BLE001
                issues.append(
                    {
                        "split": split,
                        "issue": f"unreadable_shard:{filename}:{type(error).__name__}",
                    }
                )
                continue

            if not actual_schema_matches:
                issues.append({"split": split, "issue": f"schema_mismatch:{filename}"})
            if actual_rows != expected_rows:
                issues.append({"split": split, "issue": f"row_count_mismatch:{filename}"})
            if actual_bytes != expected_bytes:
                issues.append({"split": split, "issue": f"byte_size_mismatch:{filename}"})
            if actual_digest != expected_digest:
                issues.append({"split": split, "issue": f"sha256_mismatch:{filename}"})

            if (
                actual_schema_matches
                and actual_rows == expected_rows
                and actual_bytes == expected_bytes
                and actual_digest == expected_digest
            ):
                verified_shards += 1
                rows_verified += actual_rows

        expected_total_rows = int(split_manifest.get("examples_written", -1))
        if rows_verified != expected_total_rows:
            issues.append(
                {
                    "split": split,
                    "issue": (f"split_total_rows_mismatch:{rows_verified}:{expected_total_rows}"),
                }
            )

        split_reports[split] = {
            "manifest_shards": len(shard_entries),
            "actual_shards": len(actual_names),
            "verified_shards": verified_shards,
            "rows_verified": rows_verified,
            "expected_rows": expected_total_rows,
        }

    report: dict[str, Any] = {
        "schema_version": 1,
        "validated_at_utc": datetime.now(UTC).isoformat(),
        "dataset_dir": str(root),
        "manifest_complete": True,
        "integrity_passed": not issues,
        "splits": split_reports,
        "issues": issues,
        "source_dataset_modified": False,
    }

    if report_path is not None:
        destination = report_path.expanduser().resolve()
        try:
            destination.relative_to(root)
        except ValueError:
            pass
        else:
            raise ValueError("Integrity report must be written outside the dataset.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.tmp")
        temporary.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(destination)

    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate Parquet shard hashes, schemas and row counts."
    )
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--report-path", type=Path, required=True)
    args = parser.parse_args()

    report = validate_dataset_manifest(args.dataset_dir, args.report_path)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print("Integrity report:", args.report_path)
    if not report["integrity_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
