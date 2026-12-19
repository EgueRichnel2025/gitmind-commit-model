"""Bounded-memory Parquet datasets for large pre-tokenized corpora."""

from __future__ import annotations

import bisect
import json
import random
from collections.abc import Iterator
from pathlib import Path

import pyarrow.parquet as pq
from torch.utils.data import Dataset, IterableDataset

_REQUIRED = {"input_ids", "labels"}


def parquet_files(path: Path) -> list[Path]:
    found = sorted(path.glob("*.parquet"))
    if not found:
        raise FileNotFoundError(f"No Parquet shards in {path}")
    return found


def inspect_shards(path: Path) -> tuple[list[tuple[Path, int, int]], int]:
    descriptors: list[tuple[Path, int, int]] = []
    total = 0
    for file in parquet_files(path):
        parquet = pq.ParquetFile(file)
        missing = _REQUIRED - set(parquet.schema_arrow.names)
        if missing:
            raise ValueError(f"{file} is missing columns: {sorted(missing)}")
        for group in range(parquet.num_row_groups):
            rows = parquet.metadata.row_group(group).num_rows
            descriptors.append((file, group, rows))
            total += rows
    return descriptors, total


class ParquetMapDataset(Dataset):
    """Random-access dataset with one row group cached at a time."""

    def __init__(self, path: Path, limit: int | None = None):
        self.descriptors, total = inspect_shards(Path(path))
        self.total_rows = min(total, limit) if limit is not None else total
        self.starts: list[int] = []
        offset = 0
        kept = []
        for file, group, rows in self.descriptors:
            if offset >= self.total_rows:
                break
            self.starts.append(offset)
            kept.append((file, group, min(rows, self.total_rows - offset)))
            offset += min(rows, self.total_rows - offset)
        self.descriptors = kept
        self._cached_key = None
        self._cached_rows = None

    def __len__(self) -> int:
        return self.total_rows

    def __getitem__(self, index: int) -> dict:
        if index < 0:
            index += self.total_rows
        if index < 0 or index >= self.total_rows:
            raise IndexError(index)
        slot = bisect.bisect_right(self.starts, index) - 1
        file, group, _ = self.descriptors[slot]
        key = (file, group)
        if key != self._cached_key:
            table = pq.ParquetFile(file).read_row_group(group, columns=["input_ids", "labels"])
            self._cached_rows = table.to_pylist()
            self._cached_key = key
        row = self._cached_rows[index - self.starts[slot]]
        return {"input_ids": row["input_ids"], "labels": row["labels"]}


class ParquetStream(IterableDataset):
    """Stream row groups and shuffle with a bounded-size in-memory buffer."""

    def __init__(
        self,
        path: Path,
        *,
        shuffle_buffer: int = 20_000,
        seed: int = 42,
        limit: int | None = None,
    ):
        super().__init__()
        self.path = Path(path)
        self.descriptors, total = inspect_shards(self.path)
        self.total_rows = min(total, limit) if limit is not None else total
        self.shuffle_buffer = max(1, shuffle_buffer)
        self.seed = seed
        self._epoch = 0

    def set_epoch(self, epoch: int) -> None:
        """Set the deterministic shuffle epoch (called by Transformers Trainer)."""
        if not isinstance(epoch, int) or epoch < 0:
            raise ValueError("epoch must be a non-negative integer")
        self._epoch = epoch

    def __len__(self) -> int:
        return self.total_rows

    def _rows(self, epoch: int, descriptors: list[tuple[Path, int, int]]) -> Iterator[dict]:
        order = list(descriptors)
        random.Random(self.seed + epoch).shuffle(order)
        rng = random.Random(self.seed + 10_000 + epoch)
        buffer: list[dict] = []
        seen = 0
        yielded = 0
        for file, group, _ in order:
            if seen >= self.total_rows:
                break
            table = pq.ParquetFile(file).read_row_group(group, columns=["input_ids", "labels"])
            for row in table.to_pylist():
                if seen >= self.total_rows:
                    break
                seen += 1
                item = {"input_ids": row["input_ids"], "labels": row["labels"]}
                if len(buffer) < self.shuffle_buffer:
                    buffer.append(item)
                    continue
                index = rng.randrange(len(buffer))
                yield buffer[index]
                buffer[index] = item
                yielded += 1
        rng.shuffle(buffer)
        for item in buffer:
            if yielded >= self.total_rows:
                break
            yield item
            yielded += 1

    def __iter__(self) -> Iterator[dict]:
        import torch

        worker = torch.utils.data.get_worker_info()
        if worker is not None:
            raise RuntimeError("ParquetStream currently supports a single DataLoader worker only.")
        yield from self._rows(self._epoch, self.descriptors)


_COMMIT_LEVEL_REQUIRED = {"input_ids", "labels", "is_trainable"}


def _read_commit_level_report(path: Path) -> dict | None:
    """Read a self-consistent build report when one accompanies the Parquet split."""
    report_path = Path(path) / "report.json"
    if not report_path.is_file():
        return None
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None

    count_fields = (
        "output_commits",
        "trainable_commits",
        "non_trainable_commits",
    )
    if not isinstance(report, dict):
        return None
    if report.get("split") != Path(path).name:
        return None
    if report.get("row_conservation") is not True:
        return None
    if report.get("test_split_read") is not False:
        return None
    if any(type(report.get(key)) is not int or report[key] < 0 for key in count_fields):
        return None
    if report["trainable_commits"] + report["non_trainable_commits"] != report["output_commits"]:
        return None
    return report


def _count_trainable_rows(parquet, group: int, column_index: int) -> int:
    """Use Parquet statistics for homogeneous row groups; read values only if mixed."""
    metadata = parquet.metadata.row_group(group)
    rows = metadata.num_rows
    statistics = metadata.column(column_index).statistics
    if statistics is not None and statistics.has_min_max:
        minimum = statistics.min
        maximum = statistics.max
        null_count = statistics.null_count
        if minimum is False and maximum is False:
            return 0
        if minimum is True and maximum is True and null_count is not None:
            return rows - null_count

    table = parquet.read_row_group(group, columns=["is_trainable"])
    return sum(value is True for value in table.column("is_trainable").to_pylist())


def inspect_commit_level_shards(
    path: Path,
) -> tuple[list[tuple[Path, int, int]], int]:
    """Index trainable commits, using verified report counts and Parquet statistics."""
    path = Path(path)
    report = _read_commit_level_report(path)
    all_trainable = (
        report is not None
        and report["non_trainable_commits"] == 0
        and report["trainable_commits"] == report["output_commits"]
    )

    descriptors: list[tuple[Path, int, int]] = []
    total = 0
    physical_rows = 0
    for file in parquet_files(path):
        parquet = pq.ParquetFile(file)
        missing = _COMMIT_LEVEL_REQUIRED - set(parquet.schema_arrow.names)
        if missing:
            raise ValueError(f"{file} is missing columns: {sorted(missing)}")
        column_index = parquet.schema_arrow.get_field_index("is_trainable")
        for group in range(parquet.num_row_groups):
            rows = parquet.metadata.row_group(group).num_rows
            physical_rows += rows
            trainable_count = (
                rows
                if all_trainable
                else _count_trainable_rows(parquet, group, column_index)
            )
            if trainable_count:
                descriptors.append((file, group, trainable_count))
                total += trainable_count

    if report is not None:
        if physical_rows != report["output_commits"]:
            raise ValueError(
                f"{path} contains {physical_rows} Parquet rows, but its build report "
                f"declares {report['output_commits']} commits."
            )
        if total != report["trainable_commits"]:
            raise ValueError(
                f"{path} contains {total} trainable commits, but its build report "
                f"declares {report['trainable_commits']}."
            )

    return descriptors, total


class CommitLevelParquetMapDataset(Dataset):
    """Random-access commit-level dataset; incomplete/inconsistent commits are excluded."""

    def __init__(self, path: Path, limit: int | None = None):
        self.descriptors, total = inspect_commit_level_shards(Path(path))
        self.total_rows = min(total, limit) if limit is not None else total
        self.starts: list[int] = []
        offset = 0
        kept: list[tuple[Path, int, int]] = []
        for file, group, trainable_rows in self.descriptors:
            if offset >= self.total_rows:
                break
            count = min(trainable_rows, self.total_rows - offset)
            self.starts.append(offset)
            kept.append((file, group, count))
            offset += count
        self.descriptors = kept
        self._row_group_cache: dict[tuple[Path, int], list[dict]] = {}

    def __len__(self) -> int:
        return self.total_rows

    def __getitem__(self, index: int) -> dict:
        if index < 0:
            index += self.total_rows
        if index < 0 or index >= self.total_rows:
            raise IndexError(index)
        slot = bisect.bisect_right(self.starts, index) - 1
        file, group, _ = self.descriptors[slot]
        key = (file, group)
        if key not in self._row_group_cache:
            table = pq.ParquetFile(file).read_row_group(
                group, columns=["input_ids", "labels", "is_trainable"]
            )
            self._row_group_cache[key] = [
                {"input_ids": row["input_ids"], "labels": row["labels"]}
                for row in table.to_pylist()
                if row["is_trainable"] is True
            ]

        rows = self._row_group_cache[key]
        row = rows[index - self.starts[slot]]
        return row


class CommitLevelParquetStream(IterableDataset):
    """Bounded-buffer stream of trainable commit-level rows only."""

    def __init__(
        self,
        path: Path,
        *,
        shuffle_buffer: int = 5_000,
        seed: int = 42,
        limit: int | None = None,
    ):
        super().__init__()
        self.path = Path(path)
        self.descriptors, total = inspect_commit_level_shards(self.path)
        self.total_rows = min(total, limit) if limit is not None else total
        self.shuffle_buffer = max(1, shuffle_buffer)
        self.seed = seed
        self._epoch = 0

    def set_epoch(self, epoch: int) -> None:
        if not isinstance(epoch, int) or epoch < 0:
            raise ValueError("epoch must be a non-negative integer")
        self._epoch = epoch

    def __len__(self) -> int:
        return self.total_rows

    def _rows(self) -> Iterator[dict]:
        order = list(self.descriptors)
        random.Random(self.seed + self._epoch).shuffle(order)
        rng = random.Random(self.seed + 10_000 + self._epoch)
        buffer: list[dict] = []
        seen = 0
        yielded = 0

        for file, group, _ in order:
            if seen >= self.total_rows:
                break
            table = pq.ParquetFile(file).read_row_group(
                group, columns=["input_ids", "labels", "is_trainable"]
            )
            for row in table.to_pylist():
                if row["is_trainable"] is not True:
                    continue
                if seen >= self.total_rows:
                    break
                seen += 1
                item = {"input_ids": row["input_ids"], "labels": row["labels"]}
                if len(buffer) < self.shuffle_buffer:
                    buffer.append(item)
                    continue
                index = rng.randrange(len(buffer))
                yield buffer[index]
                buffer[index] = item
                yielded += 1

        rng.shuffle(buffer)
        for item in buffer:
            if yielded >= self.total_rows:
                break
            yield item
            yielded += 1

    def __iter__(self) -> Iterator[dict]:
        import torch

        worker = torch.utils.data.get_worker_info()
        if worker is not None:
            raise RuntimeError(
                "CommitLevelParquetStream currently supports a single DataLoader worker only."
            )
        yield from self._rows()
