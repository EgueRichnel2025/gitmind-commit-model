from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")
from gitmind_commit_model.training.parquet_data import (
    CommitLevelParquetMapDataset,
    CommitLevelParquetStream,
    ParquetMapDataset,
)
from gitmind_commit_model.training.hierarchical_t5 import collate_commit_chunks
from gitmind_commit_model.training.runner import load_split

SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "build_commit_level_dataset.py"
spec = importlib.util.spec_from_file_location("build_commit_level_dataset", SCRIPT_PATH)
assert spec is not None and spec.loader is not None
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def _write_source_shard(path: Path) -> None:
    con = duckdb.connect()
    try:
        con.execute(
            f"""
            COPY (
                SELECT * FROM (VALUES
                    ('A', 1, 2, 1, 101, 'repo/a', 'hash-a', 'Python', 'MIT',
                     'b.py', 'modify', 0, [11,12], [501,502], 2, 2),
                    ('B', 0, 1, 2, 201, 'repo/b', 'hash-b', 'Python', 'MIT',
                     'c.py', 'add', 0, [21], [601], 1, 1),
                    ('A', 0, 2, 0, 100, 'repo/a', 'hash-a', 'Python', 'MIT',
                     'a.py', 'add', 0, [1,2], [501,502], 2, 2),
                    ('C', 0, 2, 3, 301, 'repo/c', 'hash-c', 'Python', 'MIT',
                     'd.py', 'modify', 0, [31], [701], 1, 1),
                    ('C', 1, 2, 4, 302, 'repo/c', 'hash-c', 'Python', 'MIT',
                     'd.py', 'modify', 0, [32], [702], 1, 1),
                    ('D', 0, 3, 5, 401, 'repo/d', 'hash-d', 'Python', 'MIT',
                     'e.py', 'modify', 0, [41], [801], 1, 1),
                    ('D', 2, 3, 6, 403, 'repo/d', 'hash-d', 'Python', 'MIT',
                     'e.py', 'modify', 0, [43], [801], 1, 1)
                ) AS t(
                    commit_id, chunk_index, chunk_count, source_row_index,
                    example_id, repository, commit_hash, language, license,
                    file_path, change_type, file_section_index, input_ids,
                    labels, source_length, target_length
                )
            ) TO '{path}' (FORMAT PARQUET)
            """
        )
    finally:
        con.close()


def test_grouped_dataset_preserves_order_targets_and_integrity(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    output_root = tmp_path / "output"
    source_split = source_root / "train"
    source_split.mkdir(parents=True)
    _write_source_shard(source_split / "part-00000.parquet")

    con = duckdb.connect()
    try:
        report = builder.build_split(con, source_root, output_root, "train", "1GB")
        output_glob = output_root / "train" / "part-*.parquet"
        rows = con.execute(
            f"""
            SELECT commit_id, chunk_indices, input_ids, labels,
                   is_complete, is_trainable, integrity_status
            FROM read_parquet('{output_glob}')
            ORDER BY commit_id
            """
        ).fetchall()
    finally:
        con.close()

    assert report["source_rows"] == 7
    assert report["output_rows"] == 7
    assert report["output_commits"] == 4
    assert report["output_files"] == report["bucket_count_written"]
    assert report["row_conservation"] is True

    # The existing Parquet reader accepts the nested [chunks][tokens] input shape.
    parquet_dataset = ParquetMapDataset(output_root / "train")
    assert len(parquet_dataset) == 4
    sample = parquet_dataset[0]
    assert isinstance(sample["input_ids"], list)
    assert isinstance(sample["input_ids"][0], list)

    # Commit-level readers must exclude incomplete/conflicting commits.
    commit_dataset = CommitLevelParquetMapDataset(output_root / "train")
    runner_validation_view = load_split(
        output_root / "train", limit=None, model_mode="hierarchical"
    )
    assert isinstance(runner_validation_view, CommitLevelParquetMapDataset)
    assert len(commit_dataset) == 2
    commit_rows = [commit_dataset[index] for index in range(len(commit_dataset))]
    assert all(isinstance(row["input_ids"][0], list) for row in commit_rows)
    assert {tuple(row["labels"]) for row in commit_rows} == {(501, 502), (601,)}

    streamed = list(CommitLevelParquetStream(output_root / "train", shuffle_buffer=1))
    assert len(streamed) == 2
    assert {tuple(row["labels"]) for row in streamed} == {(501, 502), (601,)}

    batch = collate_commit_chunks(
        commit_rows,
        pad_token_id=0,
    )
    assert batch["input_ids"].ndim == 3
    assert batch["input_ids"].shape[0] == 2
    assert batch["labels"].shape[0] == 2

    # Chunks for commit A were deliberately shuffled in the input shard.
    assert rows[0] == ("A", [0, 1], [[1, 2], [11, 12]], [501, 502], True, True, "ok")
    assert rows[1][0:6] == ("B", [0], [[21]], [601], True, True)

    # C is complete but has conflicting target labels, so it is not trainable.
    assert rows[2][0] == "C"
    assert rows[2][4:6] == (True, False)
    assert rows[2][6] == "multiple_target_variants"

    # D declares three chunks but only indices 0 and 2 are present.
    assert rows[3][0] == "D"
    assert rows[3][1] == [0, 2]
    assert rows[3][4:6] == (False, False)
    assert "missing_or_out_of_order_chunks" in rows[3][6]



def test_main_uses_a_fresh_duckdb_connection_for_each_split(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "source"
    output_root = tmp_path / "output"

    for split in ("train", "validation"):
        split_dir = source_root / split
        split_dir.mkdir(parents=True)
        _write_source_shard(split_dir / "part-00000.parquet")

    monkeypatch.setattr(
        "sys.argv",
        [
            "build_commit_level_dataset.py",
            "--source-root", str(source_root),
            "--output-root", str(output_root),
            "--splits", "train", "validation",
            "--memory-limit", "1GB",
            "--bucket-count", "8",
        ],
    )
    builder.main()

    manifest = __import__("json").loads(
        (output_root / "manifest.json").read_text(encoding="utf-8")
    )
    reports = {report["split"]: report for report in manifest["reports"]}
    assert set(reports) == {"train", "validation"}
    assert reports["train"]["row_conservation"] is True
    assert reports["validation"]["row_conservation"] is True
    assert reports["train"]["source_rows"] == 7
    assert reports["validation"]["source_rows"] == 7
    assert len(list((output_root / "train").glob("part-*.parquet"))) > 0
    assert len(list((output_root / "validation").glob("part-*.parquet"))) > 0


def test_builder_resumes_from_verified_existing_hash_buckets(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    output_root = tmp_path / "output"
    source_split = source_root / "train"
    source_split.mkdir(parents=True)
    _write_source_shard(source_split / "part-00000.parquet")

    bucket_root = output_root / ".work" / "train" / "buckets"
    bucket_root.parent.mkdir(parents=True)
    con = duckdb.connect()
    try:
        con.execute("SET partitioned_write_max_open_files = 2")
        con.execute(
            f"""
            COPY (
                SELECT *,
                    CASE WHEN commit_id IN ('A', 'C') THEN 0 ELSE 1 END::INTEGER AS _bucket
                FROM read_parquet('{source_split / "*.parquet"}')
            ) TO '{bucket_root}'
            (FORMAT PARQUET, PARTITION_BY (_bucket), COMPRESSION ZSTD)
            """
        )
        report = builder.build_split(
            con, source_root, output_root, "train", "1GB", bucket_count=2
        )
        output_glob = output_root / "train" / "part-*.parquet"
        output_rows = con.execute(
            f"SELECT count(*) FROM read_parquet('{output_glob}')"
        ).fetchone()[0]
    finally:
        con.close()

    assert report["resumed_existing_partitions"] is True
    assert report["source_rows"] == 7
    assert report["output_rows"] == 7
    assert report["row_conservation"] is True
    assert output_rows == 4
    assert report["bucket_count_written"] == 2
    assert not (output_root / ".work" / "train").exists()
