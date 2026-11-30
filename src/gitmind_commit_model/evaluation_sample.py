"""Deterministic, validation-only sample creation and verification."""

from __future__ import annotations

import hashlib
import json
import random
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gitmind_commit_model.training.parquet_data import ParquetMapDataset


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_validation_dataset(
    dataset_dir: Path,
) -> tuple[Path, Path, dict[str, Any], int, list[dict[str, Any]]]:
    """Validate only dataset_dir/validation; this function never opens test."""
    root = Path(dataset_dir).resolve()
    validation_dir = root / "validation"
    manifest_path = root / "manifest.json"
    if not validation_dir.is_dir() or validation_dir.name != "validation":
        raise FileNotFoundError(f"Validation directory not found: {validation_dir}")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Dataset manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    validation_info = manifest.get("splits", {}).get("validation")
    if not isinstance(validation_info, dict) or validation_info.get("completed") is not True:
        raise ValueError("Manifest does not mark the validation split as complete.")
    expected = {item["filename"] for item in validation_info.get("shards", [])}
    actual_files = sorted(validation_dir.glob("*.parquet"))
    actual = {path.name for path in actual_files}
    if expected != actual:
        raise ValueError(
            f"Validation shard inventory mismatch: missing={sorted(expected - actual)[:5]}, "
            f"extra={sorted(actual - expected)[:5]}"
        )
    dataset = ParquetMapDataset(validation_dir)
    total_rows = len(dataset)
    expected_rows = int(validation_info["examples_written"])
    if total_rows != expected_rows:
        raise ValueError(
            f"Validation row count mismatch: parquet={total_rows}, manifest={expected_rows}"
        )
    shard_inventory = [
        {"filename": path.name, "size_bytes": path.stat().st_size} for path in actual_files
    ]
    return root, manifest_path, manifest, total_rows, shard_inventory


def create_validation_sample(
    dataset_dir: Path, *, sample_size: int = 1000, seed: int = 20261130
) -> dict[str, Any]:
    if sample_size < 1:
        raise ValueError("sample_size must be positive")
    root, manifest_path, _, total_rows, inventory = inspect_validation_dataset(dataset_dir)
    if sample_size > total_rows:
        raise ValueError(f"Requested {sample_size} examples, but validation contains {total_rows}")
    indices = sorted(random.Random(seed).sample(range(total_rows), sample_size))
    return {
        "schema_version": 1,
        "split": "validation",
        "dataset_root_name": root.name,
        "manifest_sha256": sha256_file(manifest_path),
        "validation_examples": total_rows,
        "sample_size": sample_size,
        "seed": seed,
        "indices": indices,
        "validation_shards": inventory,
        "created_utc": datetime.now(UTC).isoformat(),
    }


def load_and_verify_validation_sample(
    dataset_dir: Path, sample_path: Path
) -> tuple[ParquetMapDataset, dict[str, Any]]:
    root, manifest_path, _, total_rows, inventory = inspect_validation_dataset(dataset_dir)
    sample = json.loads(Path(sample_path).read_text(encoding="utf-8"))
    if sample.get("split") != "validation":
        raise ValueError("Only a sample explicitly marked split='validation' is accepted.")
    if sample.get("dataset_root_name") != root.name:
        raise ValueError("The sample belongs to a different dataset root.")
    if sample.get("manifest_sha256") != sha256_file(manifest_path):
        raise ValueError("Dataset manifest changed after the sample was created.")
    if (
        sample.get("validation_examples") != total_rows
        or sample.get("validation_shards") != inventory
    ):
        raise ValueError("Validation shard inventory or row count changed after sample creation.")
    indices = sample.get("indices")
    if not isinstance(indices, list) or not indices:
        raise ValueError("Sample must contain a non-empty list of indices.")
    if any(not isinstance(index, int) or isinstance(index, bool) for index in indices):
        raise ValueError("Sample indices must be integers.")
    if indices != sorted(set(indices)) or indices[0] < 0 or indices[-1] >= total_rows:
        raise ValueError("Sample indices must be unique, sorted and within validation bounds.")
    if sample.get("sample_size") != len(indices):
        raise ValueError("Sample size metadata does not match the index list.")
    return ParquetMapDataset(root / "validation"), sample


def select_evaluation_indices(
    sample_indices: list[int], *, max_examples: int | None, seed: int
) -> list[int]:
    """Select a reproducible random subset from the frozen indices, never a sorted prefix."""
    if max_examples is None:
        return list(sample_indices)
    if max_examples < 1:
        raise ValueError("max_examples must be positive")
    if max_examples > len(sample_indices):
        raise ValueError("max_examples exceeds the frozen validation sample size")
    return sorted(random.Random(seed).sample(sample_indices, max_examples))
