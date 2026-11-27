import json

from gitmind_commit_model.data.dataset_builder import write_parquet_shard
from scripts.validate_dataset_manifest import validate_dataset_manifest


def _example():
    return {
        "example_id": "example-1",
        "commit_id": "commit-1",
        "source_row_index": 1,
        "repository": "org/repo",
        "commit_hash": "a" * 40,
        "language": "Python",
        "license": "MIT License",
        "file_path": "src/app.py",
        "change_type": "MODIFIED",
        "file_section_index": 0,
        "chunk_index": 0,
        "chunk_count": 1,
        "source_length": 3,
        "target_length": 2,
        "input_ids": [1, 2, 3],
        "labels": [4, 5],
    }


def _dataset(root):
    root.mkdir()
    metadata = {}
    for split in ("train", "validation", "test"):
        split_dir = root / split
        split_dir.mkdir()
        shard = write_parquet_shard(
            [_example()],
            split_directory=split_dir,
            part_index=0,
        )
        metadata[split] = {
            "completed": True,
            "examples_written": 1,
            "shards": [
                {
                    "filename": shard["file"],
                    "rows": shard["rows"],
                    "bytes": shard["bytes"],
                    "sha256": shard["sha256"],
                }
            ],
        }
    (root / "manifest.json").write_text(json.dumps({"complete": True, "splits": metadata}))


def test_manifest_validation_passes_for_valid_dataset(tmp_path):
    dataset = tmp_path / "dataset"
    report_path = tmp_path / "reports" / "integrity.json"
    _dataset(dataset)

    report = validate_dataset_manifest(dataset, report_path)

    assert report["integrity_passed"] is True
    assert report["source_dataset_modified"] is False
    assert all(split["verified_shards"] == 1 for split in report["splits"].values())
    assert json.loads(report_path.read_text())["integrity_passed"] is True


def test_manifest_validation_detects_modified_shard(tmp_path):
    dataset = tmp_path / "dataset"
    _dataset(dataset)
    shard = dataset / "train" / "part-00000.parquet"
    shard.write_bytes(shard.read_bytes() + b"corruption")

    report = validate_dataset_manifest(dataset)

    assert report["integrity_passed"] is False
    assert any(
        item["issue"] == "byte_size_mismatch:part-00000.parquet" for item in report["issues"]
    )
    assert any(item["issue"] == "sha256_mismatch:part-00000.parquet" for item in report["issues"])


def test_manifest_validation_detects_missing_and_extra_shards(tmp_path):
    dataset = tmp_path / "dataset"
    _dataset(dataset)
    (dataset / "validation" / "part-00000.parquet").unlink()
    (dataset / "test" / "unexpected.parquet").write_bytes(b"not parquet")

    report = validate_dataset_manifest(dataset)

    assert any("missing_shard:part-00000.parquet" in item["issue"] for item in report["issues"])
    assert any("unexpected_shard:unexpected.parquet" in item["issue"] for item in report["issues"])


def test_integrity_report_must_be_outside_dataset(tmp_path):
    dataset = tmp_path / "dataset"
    _dataset(dataset)

    import pytest

    with pytest.raises(ValueError, match="outside"):
        validate_dataset_manifest(dataset, dataset / "integrity.json")
