import json

import pyarrow as pa
import pyarrow.parquet as pq

from gitmind_commit_model.data.dataset_builder import (
    EXAMPLE_SCHEMA,
    stable_commit_id,
)
from scripts.audit_dataset_leakage import audit_dataset
from scripts.repair_processed_dataset import repair_processed_dataset


def _example(example_id, repository, commit_hash, input_ids, labels):
    return {
        "example_id": example_id,
        "commit_id": f"old-{repository}-{commit_hash}",
        "source_row_index": 0,
        "repository": repository,
        "commit_hash": commit_hash,
        "language": "Python",
        "license": "MIT License",
        "file_path": "src/app.py",
        "change_type": "MODIFIED",
        "file_section_index": 0,
        "chunk_index": 0,
        "chunk_count": 1,
        "source_length": len(input_ids),
        "target_length": len(labels),
        "input_ids": input_ids,
        "labels": labels,
    }


def _source(root, splits):
    root.mkdir()
    for split, rows in splits.items():
        directory = root / split
        directory.mkdir()
        pq.write_table(
            pa.Table.from_pylist(rows, schema=EXAMPLE_SCHEMA),
            directory / "part-00000.parquet",
        )
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "complete": True,
                "dataset": {
                    "expected_splits": ["train", "validation", "test"],
                    "training_authorized": False,
                },
                "splits": {},
            }
        )
    )


def test_repair_prevents_repository_commit_and_input_leakage(tmp_path):
    source = tmp_path / "source"
    output = tmp_path / "repaired"
    audit_dir = tmp_path / "audit"
    _source(
        source,
        {
            "train": [
                _example("tr-1", "org/train", "hash-shared", [1, 2], [10]),
                _example("tr-2", "org/train", "hash-train-b", [1, 2], [11]),
                _example("tr-3", "org/train", "hash-train-c", [3], [12]),
            ],
            "validation": [
                _example("va-1", "org/validation", "hash-shared", [20], [20]),
                _example("va-2", "org/validation", "hash-new", [1, 2], [21]),
                _example("va-3", "org/validation", "hash-new-2", [4], [22]),
            ],
            "test": [
                _example("te-1", "org/train", "hash-test", [5], [30]),
                _example("te-2", "org/test", "hash-test-2", [4], [31]),
                _example("te-3", "org/test", "hash-test-3", [6], [32]),
            ],
        },
    )

    manifest = repair_processed_dataset(source, output, batch_size=2, output_shard_rows=2)

    train = pq.read_table(output / "train").to_pylist()
    validation = pq.read_table(output / "validation").to_pylist()
    test = pq.read_table(output / "test").to_pylist()

    assert [row["labels"] for row in train] == [[10], [11], [12]]
    assert [row["labels"] for row in validation] == [[22]]
    assert [row["labels"] for row in test] == [[32]]
    assert train[0]["commit_id"] == stable_commit_id("hash-shared")
    assert len({row["example_id"] for row in train}) == 3
    assert manifest["repository_partition_overlaps"] == 0

    report = audit_dataset(output, audit_dir, batch_size=2, flush_every=2)
    cross_split = report["cross_split"]
    assert cross_split["exact_input_signatures"]["distinct_signatures_shared_across_splits"] == 0
    assert (
        cross_split["exact_input_target_signatures"]["distinct_signatures_shared_across_splits"]
        == 0
    )
    assert cross_split["raw_git_commit_hashes"]["distinct_hashes_shared_across_splits"] == 0
    assert cross_split["repositories"]["repositories_shared_across_splits"] == 0


def test_repair_refuses_incomplete_source_and_source_overwrite(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "manifest.json").write_text(json.dumps({"complete": False}))

    import pytest

    with pytest.raises(ValueError, match="complete"):
        repair_processed_dataset(source, tmp_path / "out")
    with pytest.raises(ValueError, match="different"):
        repair_processed_dataset(source, source)


def test_repair_keeps_shared_git_repository_family_in_one_split(tmp_path):
    source = tmp_path / "source-family"
    output = tmp_path / "repaired-family"
    _source(
        source,
        {
            "train": [
                _example("tr", "org/train", "hash-train-family", [1], [1]),
            ],
            "validation": [
                _example("va-a", "org/project-main", "hash-shared-main", [2], [2]),
            ],
            "test": [
                _example("te-a", "org/project-mirror", "hash-shared-mirror", [3], [3]),
                _example("te-b", "org/test-other", "hash-test-other", [4], [4]),
            ],
        },
    )

    report = repair_processed_dataset(
        source,
        output,
        batch_size=2,
        output_shard_rows=2,
        repository_family_map={
            "org/project-main": "family-001",
            "org/project-mirror": "family-001",
        },
    )

    validation = pq.read_table(output / "validation").to_pylist()
    test = pq.read_table(output / "test").to_pylist()
    assert [row["labels"] for row in validation] == [[2]]
    assert [row["labels"] for row in test] == [[4]]
    assert report["repository_family_partition_overlaps"] == 0
    assert report["repair"]["repository_family_first_split_wins"] is True
    assert (
        report["repair"]["statistics"]["test"]["cross_split_repository_family_examples_skipped"]
        == 1
    )
