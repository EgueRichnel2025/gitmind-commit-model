"""Prepare an auditable paired sample for historical vs commit-level supervision.

This script reconstructs complete commits from the already-tokenized F4 corpus.
It never reads the test split and never modifies the source Parquet files.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

REQUIRED_COLUMNS = [
    "commit_id",
    "source_row_index",
    "repository",
    "commit_hash",
    "license",
    "file_path",
    "change_type",
    "file_section_index",
    "chunk_index",
    "chunk_count",
    "input_ids",
    "labels",
]


def evenly_spaced_shards(split_dir: Path, count: int) -> list[Path]:
    shards = sorted(split_dir.glob("*.parquet"))
    if not shards:
        raise FileNotFoundError(f"No Parquet shards in {split_dir}")
    if count >= len(shards):
        return shards
    if count < 1:
        raise ValueError("shards_per_split must be >= 1")
    indexes = (
        sorted({round(i * (len(shards) - 1) / (count - 1)) for i in range(count)})
        if count > 1
        else [0]
    )
    return [shards[i] for i in indexes]


def select_commit_ids(shard: Path, count: int, rng: random.Random) -> list[str]:
    table = pq.read_table(shard, columns=["commit_id"])
    ids = list(dict.fromkeys(table.column("commit_id").to_pylist()))
    if len(ids) <= count:
        return ids
    return rng.sample(ids, count)


def reconstruct_commit(
    rows: list[dict[str, Any]], tokenizer: Any, max_source_tokens: int
) -> tuple[dict[str, Any] | None, str | None]:
    if not rows:
        return None, "empty_commit"
    rows.sort(key=lambda row: row["chunk_index"])
    first = rows[0]
    expected = int(first["chunk_count"])
    if len(rows) != expected:
        return None, "incomplete_chunk_set"
    if [int(row["chunk_index"]) for row in rows] != list(range(expected)):
        return None, "nonsequential_chunk_indices"

    identity_fields = ("repository", "commit_hash", "license", "source_row_index", "chunk_count")
    for field in identity_fields:
        if any(row[field] != first[field] for row in rows):
            return None, f"inconsistent_{field}"

    labels = [list(row["labels"]) for row in rows]
    if any(label != labels[0] for label in labels[1:]):
        return None, "inconsistent_targets"
    reference = tokenizer.decode(labels[0], skip_special_tokens=True)

    sections: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        sections[int(row["file_section_index"])].append(row)

    reconstructed_sections = []
    overlap_sizes: list[int] = []
    for section_index in sorted(sections):
        section_rows = sorted(sections[section_index], key=lambda row: row["chunk_index"])
        first_section = section_rows[0]
        path = first_section["file_path"]
        change_type = first_section["change_type"]
        if any(
            row["file_path"] != path or row["change_type"] != change_type for row in section_rows
        ):
            return None, "inconsistent_file_section_metadata"

        header = f"File: {path}\nChange type: {change_type}\nDiff:\n"
        windows: list[list[int]] = []
        for row in section_rows:
            decoded = tokenizer.decode(row["input_ids"], skip_special_tokens=True)
            if not decoded.startswith(header):
                return None, "header_mismatch"
            if tokenizer.encode(decoded, add_special_tokens=True) != row["input_ids"]:
                return None, "input_roundtrip_mismatch"
            body = decoded[len(header) :]
            body_ids = tokenizer.encode(body, add_special_tokens=False)
            if not body_ids:
                return None, "empty_window_body"
            windows.append(body_ids)

        merged = list(windows[0])
        expected_overlap = min(32, max(0, len(windows[0]) - 1))
        for window in windows[1:]:
            if expected_overlap == 0 or merged[-expected_overlap:] != window[:expected_overlap]:
                return None, "overlap_not_recoverable"
            overlap_sizes.append(expected_overlap)
            merged.extend(window[expected_overlap:])

        diff_text = tokenizer.decode(merged, skip_special_tokens=True)
        if tokenizer.encode(diff_text, add_special_tokens=False) != merged:
            return None, "merged_diff_roundtrip_mismatch"
        reconstructed_sections.append(
            {
                "file_section_index": section_index,
                "file_path": path,
                "change_type": change_type,
                "diff_token_count": len(merged),
                "text": header + diff_text,
            }
        )

    commit_text = "\n\n".join(section["text"] for section in reconstructed_sections)
    commit_input_ids = tokenizer.encode(commit_text, add_special_tokens=True)
    if not commit_input_ids:
        return None, "empty_commit_input"

    historical_inputs = [
        {
            "chunk_index": int(row["chunk_index"]),
            "file_section_index": int(row["file_section_index"]),
            "input_ids": list(row["input_ids"]),
        }
        for row in rows
    ]
    result = {
        "commit_id": first["commit_id"],
        "source_row_index": int(first["source_row_index"]),
        "repository": first["repository"],
        "commit_hash": first["commit_hash"],
        "license": first["license"],
        "reference": reference,
        "target_ids": labels[0],
        "file_count": len(reconstructed_sections),
        "historical_chunk_count": len(historical_inputs),
        "historical_inputs": historical_inputs
        if len(commit_input_ids) <= max_source_tokens
        else None,
        "commit_input_ids": commit_input_ids
        if len(commit_input_ids) <= max_source_tokens
        else None,
        "commit_input_token_count": len(commit_input_ids),
        "overlap_sizes": overlap_sizes,
        "reconstruction_verified": True,
    }
    return result, None


def sample_split(
    dataset_dir: Path,
    split: str,
    tokenizer: Any,
    *,
    shards_per_split: int,
    commits_per_shard: int,
    seed: int,
    max_source_tokens: int,
) -> dict[str, Any]:
    selected_shards = evenly_spaced_shards(dataset_dir / split, shards_per_split)
    rng = random.Random(seed + (0 if split == "train" else 1_000_003))
    examples: list[dict[str, Any]] = []
    seen: set[str] = set()
    failures: Counter[str] = Counter()
    shard_summaries = []

    for shard_index, shard in enumerate(selected_shards):
        chosen = set(select_commit_ids(shard, commits_per_shard, rng))
        table = pq.read_table(shard, columns=REQUIRED_COLUMNS)
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in table.to_pylist():
            commit_id = row["commit_id"]
            if commit_id in chosen:
                grouped[commit_id].append(row)

        shard_fit = 0
        shard_reconstructed = 0
        for commit_id in sorted(chosen):
            if commit_id in seen:
                failures["duplicate_commit_id_in_sample"] += 1
                continue
            seen.add(commit_id)
            reconstructed, error = reconstruct_commit(
                grouped.get(commit_id, []), tokenizer, max_source_tokens
            )
            if error:
                failures[error] += 1
                continue
            shard_reconstructed += 1
            if reconstructed["commit_input_ids"] is not None:
                shard_fit += 1
            examples.append(reconstructed)

        shard_summaries.append(
            {
                "shard": shard.name,
                "selected_commit_ids": len(chosen),
                "reconstructed_commits": shard_reconstructed,
                "commit_level_fits": shard_fit,
            }
        )
        print(
            f"{split}: shard {shard_index + 1}/{len(selected_shards)} "
            f"{shard.name}: {shard_reconstructed}/{len(chosen)} reconstructed, "
            f"{shard_fit} fit",
            flush=True,
        )

    reconstructed = len(examples)
    fit = sum(example["commit_input_ids"] is not None for example in examples)
    paired = [example for example in examples if example["commit_input_ids"] is not None]
    return {
        "split": split,
        "sampled_shards": [path.name for path in selected_shards],
        "sampled_commit_ids": sum(item["selected_commit_ids"] for item in shard_summaries),
        "reconstructed_commits": reconstructed,
        "reconstruction_failures": dict(failures),
        "commit_level_fit_count": fit,
        "commit_level_fit_rate_among_reconstructed": fit / reconstructed if reconstructed else 0.0,
        "paired_comparison_count": len(paired),
        "shard_summaries": shard_summaries,
        "examples": examples,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--shards-per-split", type=int, default=6)
    parser.add_argument("--commits-per-shard", type=int, default=50)
    parser.add_argument("--seed", type=int, default=20261130)
    parser.add_argument("--max-source-tokens", type=int, default=512)
    args = parser.parse_args()

    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(args.tokenizer, local_files_only=True, use_fast=True)
    if tokenizer.vocab_size != 32100:
        raise ValueError(f"Unexpected tokenizer vocabulary size: {tokenizer.vocab_size}")

    report = {
        "schema_version": 1,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_dir": str(args.dataset_dir.resolve()),
        "dataset_revision": "5fd076e67b812a9f3d1999e5e40f71715f84bb51",
        "tokenizer": str(args.tokenizer.resolve()),
        "tokenizer_vocab_size": tokenizer.vocab_size,
        "max_source_tokens": args.max_source_tokens,
        "seed": args.seed,
        "sampling_method": "uniform commit-ID sample within evenly spaced Parquet shards",
        "test_split_read": False,
        "source_dataset_modified": False,
        "splits": {
            split: sample_split(
                args.dataset_dir,
                split,
                tokenizer,
                shards_per_split=args.shards_per_split,
                commits_per_shard=args.commits_per_shard,
                seed=args.seed,
                max_source_tokens=args.max_source_tokens,
            )
            for split in ("train", "validation")
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for split, result in report["splits"].items():
        print(
            f"{split}: reconstructed={result['reconstructed_commits']}, "
            f"fit={result['commit_level_fit_count']}, "
            f"rate={result['commit_level_fit_rate_among_reconstructed']:.3%}, "
            f"paired={result['paired_comparison_count']}"
        )
    print(f"Report: {args.output}")


if __name__ == "__main__":
    main()
