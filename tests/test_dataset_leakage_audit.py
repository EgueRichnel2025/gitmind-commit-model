import json
import struct

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from scripts.audit_dataset_leakage import (
    audit_dataset,
    input_fingerprint,
    input_target_fingerprint,
    token_sequence_bytes,
)


def _write_split(root, split, rows):
    directory = root / split
    directory.mkdir(parents=True)
    table = pa.Table.from_pylist(
        rows,
        schema=pa.schema(
            [
                pa.field("repository", pa.string()),
                pa.field("commit_hash", pa.string()),
                pa.field("input_ids", pa.list_(pa.int32())),
                pa.field("labels", pa.list_(pa.int32())),
            ]
        ),
    )
    pq.write_table(table, directory / "part-00000.parquet")


def test_token_sequence_bytes_uses_little_endian_int32() -> None:
    assert token_sequence_bytes([1, -2]) == struct.pack("<ii", 1, -2)


def test_input_fingerprint_is_exact_and_deterministic() -> None:
    assert input_fingerprint([1, 2, 3]) == input_fingerprint([1, 2, 3])
    assert input_fingerprint([1, 2, 3]) != input_fingerprint([1, 2, 4])


def test_input_target_fingerprint_includes_both_sequences() -> None:
    baseline = input_target_fingerprint([1, 2], [3])
    assert baseline == input_target_fingerprint([1, 2], [3])
    assert baseline != input_target_fingerprint([1, 2], [4])
    assert baseline != input_target_fingerprint([1, 2, 3], [])


def test_audit_detects_cross_split_exact_duplicates(tmp_path) -> None:
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    _write_split(
        dataset,
        "train",
        [
            {
                "repository": "Org/Train",
                "commit_hash": "SHARED",
                "input_ids": [1, 2, 3],
                "labels": [4, 5],
            }
        ],
    )
    _write_split(
        dataset,
        "validation",
        [
            {
                "repository": "org/validation",
                "commit_hash": "shared",
                "input_ids": [1, 2, 3],
                "labels": [4, 5],
            },
            {
                "repository": "org/validation",
                "commit_hash": "validation-only",
                "input_ids": [9],
                "labels": [8],
            },
        ],
    )
    _write_split(
        dataset,
        "test",
        [
            {
                "repository": "org/test",
                "commit_hash": "test-only",
                "input_ids": [1, 2, 3],
                "labels": [7],
            }
        ],
    )

    report = audit_dataset(
        dataset,
        tmp_path / "audit",
        batch_size=2,
        flush_every=2,
    )
    cross_split = report["cross_split"]

    assert cross_split["exact_input_signatures"]["distinct_signatures_shared_across_splits"] == 1
    assert (
        cross_split["exact_input_target_signatures"]["distinct_signatures_shared_across_splits"]
        == 1
    )
    assert cross_split["raw_git_commit_hashes"]["distinct_hashes_shared_across_splits"] == 1
    assert (
        cross_split["raw_git_commit_hashes"]["distinct_hashes_present_in_multiple_repositories"]
        == 1
    )
    assert cross_split["repositories"]["repositories_shared_across_splits"] == 0

    saved_report = json.loads((tmp_path / "audit" / "leakage_report.json").read_text())
    assert saved_report["source_data_modified"] is False


def test_audit_refuses_output_inside_dataset_directory(tmp_path) -> None:
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    for split in ("train", "validation", "test"):
        _write_split(
            dataset,
            split,
            [
                {
                    "repository": split,
                    "commit_hash": split,
                    "input_ids": [1],
                    "labels": [2],
                }
            ],
        )

    with pytest.raises(ValueError, match="outside"):
        audit_dataset(dataset, dataset / "audit")
