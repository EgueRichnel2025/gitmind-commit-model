"""Bound commit-level 512-token coverage from the processed chunk corpus.

This fast audit reads only commit/section metadata. It exactly counts commits
already represented by one complete chunk and proves rejection when a single
file section was split into multiple windows. Commits made of multiple
one-window file sections are reported as ambiguous because raw diffs are not
retained in the processed Parquet corpus.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow.compute as pc
import pyarrow.parquet as pq

COLUMNS = ["commit_id", "source_row_index", "file_section_index", "chunk_count"]


def audit_split(dataset_dir: Path, split: str, batch_size: int = 65536) -> dict[str, Any]:
    totals: Counter[str] = Counter()
    chunk_histogram: Counter[str] = Counter()
    section_histogram: Counter[str] = Counter()
    current_id: str | None = None
    current_source_index = -1
    previous_source_index = -1
    expected_chunks = 0
    section_chunks: dict[int, int] = {}

    def finish() -> None:
        if current_id is None:
            return
        actual_chunks = sum(section_chunks.values())
        totals["declared_chunks"] += expected_chunks
        totals["chunk_metadata_mismatches"] += actual_chunks != expected_chunks
        section_count = len(section_chunks)
        multi_chunk_file = any(count > 1 for count in section_chunks.values())
        totals["commits"] += 1
        totals["chunks"] += actual_chunks
        totals["multi_chunk_commits"] += actual_chunks > 1 or expected_chunks > 1
        totals["multi_file_commits"] += section_count > 1
        chunk_histogram[str(actual_chunks)] += 1
        section_histogram[str(section_count)] += 1
        if actual_chunks == 1 and expected_chunks == 1:
            totals["exact_fit_single_chunk"] += 1
        elif multi_chunk_file or (
            actual_chunks == expected_chunks and section_count < expected_chunks
        ):
            totals["definitely_too_long_single_file"] += 1
        else:
            totals["ambiguous_multi_file"] += 1

    shards = sorted((dataset_dir / split).glob("*.parquet"))
    if not shards:
        raise FileNotFoundError(f"No Parquet shards found for split {split!r}.")

    for shard_number, shard in enumerate(shards, start=1):
        parquet = pq.ParquetFile(shard)
        for batch in parquet.iter_batches(columns=COLUMNS, batch_size=batch_size):
            commit_runs = pc.run_end_encode(batch.column("commit_id"))
            run_ends = commit_runs.run_ends.to_pylist()
            run_ids = commit_runs.values.to_pylist()
            section_values = batch.column("file_section_index")
            source_values = batch.column("source_row_index")
            chunk_values = batch.column("chunk_count")
            row_start = 0

            for row_end, commit_id in zip(run_ends, run_ids, strict=True):
                source_index = int(source_values[row_start].as_py())
                declared_chunks = int(chunk_values[row_start].as_py())
                if commit_id != current_id:
                    finish()
                    if current_id is not None and source_index <= previous_source_index:
                        raise ValueError(
                            f"Non-monotonic source_row_index in {split}: "
                            f"{source_index} after {previous_source_index}."
                        )
                    previous_source_index = current_source_index
                    current_id = commit_id
                    current_source_index = source_index
                    expected_chunks = declared_chunks
                    section_chunks = {}
                elif source_index != current_source_index:
                    raise ValueError(f"Commit {commit_id} spans multiple source rows.")
                elif declared_chunks != expected_chunks:
                    raise ValueError(f"Inconsistent chunk_count for commit {commit_id}.")

                local_sections = pc.run_end_encode(
                    section_values.slice(row_start, row_end - row_start)
                )
                local_ends = local_sections.run_ends.to_pylist()
                local_ids = local_sections.values.to_pylist()
                local_start = 0
                for local_end, section_index in zip(local_ends, local_ids, strict=True):
                    section_chunks[int(section_index)] = (
                        section_chunks.get(int(section_index), 0) + local_end - local_start
                    )
                    local_start = local_end
                row_start = row_end

        print(f"{split}: {shard_number}/{len(shards)} shards", flush=True)

    finish()
    measured = totals["commits"]
    lower = totals["exact_fit_single_chunk"]
    upper = lower + totals["ambiguous_multi_file"]
    return {
        "split": split,
        "commits": measured,
        "observed_chunks": totals["chunks"],
        "declared_chunks": totals["declared_chunks"],
        "commits_with_chunk_metadata_mismatch": totals["chunk_metadata_mismatches"],
        "multi_chunk_commits": totals["multi_chunk_commits"],
        "multi_chunk_rate": totals["multi_chunk_commits"] / measured if measured else 0.0,
        "multi_file_commits": totals["multi_file_commits"],
        "exact_fit_single_chunk": lower,
        "definitely_too_long_single_file": totals["definitely_too_long_single_file"],
        "ambiguous_multi_file": totals["ambiguous_multi_file"],
        "fit_count_lower_bound": lower,
        "fit_count_upper_bound": upper,
        "fit_rate_lower_bound": lower / measured if measured else 0.0,
        "fit_rate_upper_bound": upper / measured if measured else 0.0,
        "chunk_count_histogram": dict(
            sorted(chunk_histogram.items(), key=lambda item: int(item[0]))
        ),
        "file_section_count_histogram": dict(
            sorted(section_histogram.items(), key=lambda item: int(item[0]))
        ),
        "method_note": (
            "Exact fit: one complete stored chunk. Definite rejection: at least one "
            "file section required multiple token windows, so that full file diff "
            "alone exceeds the 512-token input budget. Ambiguous: multiple file "
            "sections each fit individually; their combined serialized input may "
            "or may not fit. Raw diffs are absent, so ambiguous cases require a "
            "separate sampled reconstruction to estimate the final coverage."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--splits", nargs="+", default=["train", "validation"])
    parser.add_argument("--batch-size", type=int, default=65536)
    args = parser.parse_args()
    report = {
        "schema_version": 1,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_dir": str(args.dataset_dir.resolve()),
        "max_source_tokens": 512,
        "source_dataset_modified": False,
        "splits": {
            split: audit_split(args.dataset_dir, split, args.batch_size) for split in args.splits
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Report: {args.output}")


if __name__ == "__main__":
    main()
