"""Stratified quality sample for tokenized processed Parquet partitions."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

SPLITS = ("train", "validation", "test")


def _quantile(values: list[int], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return round(ordered[lower] * (1 - fraction) + ordered[upper] * fraction, 2)


def _summary(values: list[int]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "min": None,
            "mean": None,
            "median": None,
            "p90": None,
            "p95": None,
            "max": None,
        }
    return {
        "count": len(values),
        "min": min(values),
        "mean": round(statistics.fmean(values), 2),
        "median": _quantile(values, 0.5),
        "p90": _quantile(values, 0.9),
        "p95": _quantile(values, 0.95),
        "max": max(values),
    }


def audit_processed_quality(
    dataset_dir: Path,
    *,
    sample_per_row_group: int = 32,
) -> dict[str, Any]:
    """Sample first/middle/last row groups of each shard without saving code."""
    import pyarrow.parquet as pq

    root = dataset_dir.expanduser().resolve()
    if sample_per_row_group < 1:
        raise ValueError("sample_per_row_group must be positive.")

    split_reports: dict[str, Any] = {}
    all_languages: set[str] = set()

    for split in SPLITS:
        paths = sorted((root / split).glob("*.parquet"))
        if not paths:
            raise FileNotFoundError(f"No Parquet shards found for {split}.")
        language_counts: Counter[str] = Counter()
        license_counts: Counter[str] = Counter()
        extension_counts: Counter[str] = Counter()
        change_type_counts: Counter[str] = Counter()
        source_lengths: list[int] = []
        target_lengths: list[int] = []
        chunk_counts: list[int] = []
        examples = 0
        shards_with_sample = 0
        sampled_groups = 0
        duplicate_inputs_in_sample: Counter[tuple[int, ...]] = Counter()
        examples_at_source_limit = 0
        examples_at_target_limit = 0
        source_violations = 0
        target_violations = 0
        missing_columns: list[str] = []

        for shard_path in paths:
            parquet = pq.ParquetFile(shard_path)
            available_columns = set(parquet.schema_arrow.names)
            required = {
                "language",
                "license",
                "file_path",
                "change_type",
                "input_ids",
                "labels",
                "source_length",
                "target_length",
                "chunk_count",
            }
            absent = sorted(required - available_columns)
            if absent:
                missing_columns.extend(absent)
                continue
            group_count = parquet.metadata.num_row_groups
            selected_groups = sorted({0, group_count // 2, group_count - 1})
            shard_sampled = False
            for group_index in selected_groups:
                batch_iterator = parquet.iter_batches(
                    batch_size=sample_per_row_group,
                    row_groups=[group_index],
                    columns=sorted(required),
                )
                batch = next(batch_iterator, None)
                if batch is None or batch.num_rows == 0:
                    continue
                # Read only one small batch from each selected row group.
                # This avoids materializing 100k-row row groups just to keep 32.
                rows = batch.to_pylist()
                sampled_groups += 1
                shard_sampled = True
                for row in rows:
                    examples += 1
                    language = str(row.get("language") or "unknown")
                    license_name = str(row.get("license") or "unknown")
                    extension = PurePosixPath(str(row.get("file_path") or "")).suffix.casefold()
                    language_counts[language] += 1
                    license_counts[license_name] += 1
                    extension_counts[extension or "[no extension]"] += 1
                    change_type_counts[str(row.get("change_type") or "unknown")] += 1
                    source_len = int(row.get("source_length") or len(row["input_ids"] or []))
                    target_len = int(row.get("target_length") or len(row["labels"] or []))
                    chunk_count = int(row.get("chunk_count") or 0)
                    source_lengths.append(source_len)
                    target_lengths.append(target_len)
                    chunk_counts.append(chunk_count)
                    if source_len > 512:
                        source_violations += 1
                    if target_len > 128:
                        target_violations += 1
                    if source_len >= 500:
                        examples_at_source_limit += 1
                    if target_len >= 120:
                        examples_at_target_limit += 1
                    duplicate_inputs_in_sample[tuple(row["input_ids"] or [])] += 1
                # row objects are discarded after the selected row group.
            if shard_sampled:
                shards_with_sample += 1

        all_languages.update(language_counts)
        split_reports[split] = {
            "shards_total": len(paths),
            "shards_sampled": shards_with_sample,
            "row_groups_sampled": sampled_groups,
            "examples_sampled": examples,
            "language_count": len(language_counts),
            "language_counts": dict(sorted(language_counts.items())),
            "license_counts": dict(sorted(license_counts.items())),
            "file_extensions": dict(extension_counts.most_common(30)),
            "change_types": dict(change_type_counts),
            "source_token_lengths": _summary(source_lengths),
            "target_token_lengths": _summary(target_lengths),
            "chunk_count_distribution": dict(sorted(Counter(chunk_counts).items())),
            "source_examples_at_or_above_500_tokens": examples_at_source_limit,
            "target_examples_at_or_above_120_tokens": examples_at_target_limit,
            "source_length_violations_over_512": source_violations,
            "target_length_violations_over_128": target_violations,
            "duplicate_input_signatures_within_sample": sum(
                count > 1 for count in duplicate_inputs_in_sample.values()
            ),
            "missing_required_columns": sorted(set(missing_columns)),
        }

    report = {
        "schema_version": 1,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_dir": str(root),
        "sample_per_row_group": sample_per_row_group,
        "sampling_strategy": (
            "first batch from the first, middle and last row groups of each shard"
        ),
        "languages_seen_across_splits": sorted(all_languages),
        "split_reports": split_reports,
        "source_code_or_commit_messages_saved": False,
        "training_authorized": False,
        "limitations": [
            "Sample statistics are not full-corpus exact distributions.",
            "This tokenized dataset no longer contains raw diffs for review.",
            "Near-duplicate code is not measured by this report.",
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sample-per-row-group", type=int, default=32)
    args = parser.parse_args()
    report = audit_processed_quality(
        args.dataset_dir,
        sample_per_row_group=args.sample_per_row_group,
    )
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "output": str(output),
                "languages": report["languages_seen_across_splits"],
                "split_samples": {
                    split: values["examples_sampled"]
                    for split, values in report["split_reports"].items()
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
