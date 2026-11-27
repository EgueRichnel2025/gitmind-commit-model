"""Resumable, row-group-aware iteration over pinned Hugging Face Parquet shards."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

DATASET_REPOSITORY = "JetBrains-Research/commit-chronicle"


def iter_parquet_rows_from_offset(
    metadata_path: Path,
    *,
    revision: str,
    start_row: int,
    split: str = "train",
    batch_size: int = 4_096,
    cache_dir: Path | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield source rows from a global offset using resumable HF Hub downloads.

    The metadata file must contain an ordered list of objects with path, rows,
    and row_groups fields. Every downloaded Parquet footer is checked before
    reading. Hugging Face Hub/Xet keeps completed files in a persistent cache,
    so interrupted transfers can resume without restarting an HTTP stream.
    """
    if not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
        raise ValueError("revision must be an immutable 40-character commit SHA.")
    if start_row < 0:
        raise ValueError("start_row must be non-negative.")
    if batch_size < 1:
        raise ValueError("batch_size must be positive.")
    if split not in {"train", "validation", "test"}:
        raise ValueError(f"Unsupported split: {split}")

    metadata: list[dict[str, Any]] = json.loads(Path(metadata_path).read_text(encoding="utf-8"))
    if not metadata:
        raise ValueError(f"No Parquet files listed in {metadata_path}.")

    expected_indices: list[int] = []
    total_rows = 0
    for item in metadata:
        path = str(item["path"])
        match = re.search("/" + split + r"-(\d+)-of-(\d+)-[^/]+\.parquet$", path)
        if not match:
            raise ValueError(f"Unexpected {split} Parquet path: {path}")
        expected_indices.append(int(match.group(1)))
        if int(item["rows"]) < 1 or int(item["row_groups"]) < 1:
            raise ValueError(f"Invalid Parquet metadata for {path}.")
        total_rows += int(item["rows"])

    if expected_indices != list(range(len(metadata))):
        raise ValueError("Parquet metadata must be complete and ordered by shard index.")
    if start_row > total_rows:
        raise ValueError(
            f"Checkpoint row {start_row:,} exceeds {split} source size {total_rows:,}."
        )
    if start_row == total_rows:
        return

    import pyarrow.parquet as parquet
    from huggingface_hub import hf_hub_download

    cache_directory = cache_dir or (Path.home() / ".cache" / "huggingface" / "hub")
    cache_directory.mkdir(parents=True, exist_ok=True)

    rows_before_file = 0
    for item in metadata:
        expected_rows = int(item["rows"])
        file_end = rows_before_file + expected_rows
        if file_end <= start_row:
            rows_before_file = file_end
            continue

        local_offset = max(0, start_row - rows_before_file)
        source_path = str(item["path"])
        print(
            f"{split}: récupération HF Hub/Xet — {Path(source_path).name} "
            f"(ligne locale {local_offset:,}/{expected_rows:,}).",
            flush=True,
        )
        local_path = hf_hub_download(
            repo_id=DATASET_REPOSITORY,
            filename=source_path,
            repo_type="dataset",
            revision=revision,
            cache_dir=str(cache_directory),
        )
        parquet_file = parquet.ParquetFile(local_path)
        file_metadata = parquet_file.metadata
        if file_metadata.num_rows != expected_rows:
            raise RuntimeError(
                f"Source row-count mismatch for {source_path}: "
                f"expected {expected_rows}, got {file_metadata.num_rows}."
            )
        if file_metadata.num_row_groups != int(item["row_groups"]):
            raise RuntimeError(
                f"Source row-group mismatch for {source_path}: "
                f"expected {item['row_groups']}, got {file_metadata.num_row_groups}."
            )

        rows_before_group = 0
        first_group = 0
        rows_to_skip = local_offset
        for group_index in range(file_metadata.num_row_groups):
            group_rows = file_metadata.row_group(group_index).num_rows
            if rows_before_group + group_rows > local_offset:
                first_group = group_index
                rows_to_skip = local_offset - rows_before_group
                break
            rows_before_group += group_rows

        selected_groups = list(range(first_group, file_metadata.num_row_groups))
        for batch in parquet_file.iter_batches(
            batch_size=batch_size,
            row_groups=selected_groups,
        ):
            rows = batch.to_pylist()
            if rows_to_skip:
                if rows_to_skip >= len(rows):
                    rows_to_skip -= len(rows)
                    continue
                rows = rows[rows_to_skip:]
                rows_to_skip = 0
            yield from rows

        rows_before_file = file_end
