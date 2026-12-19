from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import gitmind_commit_model.training.parquet_data as parquet_data
from gitmind_commit_model.training.parquet_data import inspect_commit_level_shards


def _write_split(path: Path, trainable_values: list[bool], *, row_group_size: int = 2) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    shard = path / "part-00000.parquet"
    table = pa.table(
        {
            "commit_id": [f"commit-{index}" for index in range(len(trainable_values))],
            "input_ids": [[[index + 1, index + 2]] for index in range(len(trainable_values))],
            "labels": [[index + 3] for index in range(len(trainable_values))],
            "is_trainable": trainable_values,
        }
    )
    pq.write_table(table, shard, row_group_size=row_group_size)
    return shard


def _write_report(path: Path, *, output: int, trainable: int, non_trainable: int) -> None:
    (path / "report.json").write_text(
        json.dumps(
            {
                "split": path.name,
                "output_commits": output,
                "trainable_commits": trainable,
                "non_trainable_commits": non_trainable,
                "row_conservation": True,
                "test_split_read": False,
            }
        ),
        encoding="utf-8",
    )


def test_all_trainable_report_skips_row_value_scans(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    split = tmp_path / "train"
    shard = _write_split(split, [True, True, True, True, True])
    _write_report(split, output=5, trainable=5, non_trainable=0)

    def unexpected_scan(*_args, **_kwargs):
        raise AssertionError("The verified all-trainable report should avoid reading is_trainable values.")

    monkeypatch.setattr(parquet_data, "_count_trainable_rows", unexpected_scan)
    descriptors, total = inspect_commit_level_shards(split)

    assert total == 5
    assert sum(count for _, _, count in descriptors) == 5
    assert sum(pq.ParquetFile(file).metadata.row_group(group).num_rows for file, group, _ in descriptors) == 5
    assert all(file == shard for file, _, _ in descriptors)


def test_parquet_statistics_count_uniform_groups_and_read_mixed_groups(tmp_path: Path) -> None:
    split = tmp_path / "train"
    _write_split(split, [True, False, True, True], row_group_size=2)

    descriptors, total = inspect_commit_level_shards(split)

    assert total == 3
    assert [(group, count) for _, group, count in descriptors] == [(0, 1), (1, 2)]


def test_build_report_mismatch_fails_closed(tmp_path: Path) -> None:
    split = tmp_path / "validation"
    _write_split(split, [True, False, True])
    _write_report(split, output=4, trainable=4, non_trainable=0)

    with pytest.raises(ValueError, match="Parquet rows"):
        inspect_commit_level_shards(split)
