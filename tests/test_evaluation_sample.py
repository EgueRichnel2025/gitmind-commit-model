import json
from pathlib import Path

import pytest

import gitmind_commit_model.evaluation_sample as sample_module


class FakeDataset:
    def __init__(self, path):
        assert Path(path).name == "validation"

    def __len__(self):
        return 50


def make_dataset_root(tmp_path, monkeypatch):
    root = tmp_path / "fixture-dataset"
    validation = root / "validation"
    validation.mkdir(parents=True)
    shard = validation / "validation-000.parquet"
    shard.write_bytes(b"synthetic shard inventory fixture")
    manifest = {
        "complete": True,
        "splits": {
            "validation": {
                "completed": True,
                "examples_written": 50,
                "shards": [{"filename": shard.name}],
            },
            "test": {"completed": True, "examples_written": 999, "shards": []},
        },
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(sample_module, "ParquetMapDataset", FakeDataset)
    return root


def test_sample_indices_are_deterministic_sorted_and_unique(tmp_path, monkeypatch):
    root = make_dataset_root(tmp_path, monkeypatch)
    first = sample_module.create_validation_sample(root, sample_size=20, seed=123)
    second = sample_module.create_validation_sample(root, sample_size=20, seed=123)
    assert first["indices"] == second["indices"]
    assert first["indices"] == sorted(set(first["indices"]))
    assert first["split"] == "validation"
    assert len(first["indices"]) == 20


def test_sample_verification_accepts_only_frozen_validation_inventory(tmp_path, monkeypatch):
    root = make_dataset_root(tmp_path, monkeypatch)
    payload = sample_module.create_validation_sample(root, sample_size=10)
    sample_path = tmp_path / "sample.json"
    sample_path.write_text(json.dumps(payload), encoding="utf-8")
    dataset, loaded = sample_module.load_and_verify_validation_sample(root, sample_path)
    assert isinstance(dataset, FakeDataset)
    assert loaded["indices"] == payload["indices"]


def test_sample_verification_rejects_test_split(tmp_path, monkeypatch):
    root = make_dataset_root(tmp_path, monkeypatch)
    payload = sample_module.create_validation_sample(root, sample_size=10)
    payload["split"] = "test"
    sample_path = tmp_path / "sample.json"
    sample_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="validation"):
        sample_module.load_and_verify_validation_sample(root, sample_path)


def test_sample_verification_rejects_changed_manifest(tmp_path, monkeypatch):
    root = make_dataset_root(tmp_path, monkeypatch)
    payload = sample_module.create_validation_sample(root, sample_size=10)
    sample_path = tmp_path / "sample.json"
    sample_path.write_text(json.dumps(payload), encoding="utf-8")
    manifest_path = root / "manifest.json"
    manifest_path.write_text(manifest_path.read_text() + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest changed"):
        sample_module.load_and_verify_validation_sample(root, sample_path)


def test_sample_verification_rejects_shard_inventory_change(tmp_path, monkeypatch):
    root = make_dataset_root(tmp_path, monkeypatch)
    payload = sample_module.create_validation_sample(root, sample_size=10)
    sample_path = tmp_path / "sample.json"
    sample_path.write_text(json.dumps(payload), encoding="utf-8")
    (root / "validation" / "extra.parquet").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="inventory mismatch"):
        sample_module.load_and_verify_validation_sample(root, sample_path)


def test_evaluation_subset_is_deterministic_random_and_not_sorted_prefix():
    indices = list(range(0, 2000, 2))
    first = sample_module.select_evaluation_indices(indices, max_examples=50, seed=20261130)
    second = sample_module.select_evaluation_indices(indices, max_examples=50, seed=20261130)
    assert first == second
    assert len(first) == 50
    assert first == sorted(set(first))
    assert first != indices[:50]


def test_evaluation_subset_rejects_oversized_request():
    with pytest.raises(ValueError, match="exceeds"):
        sample_module.select_evaluation_indices([1, 2, 3], max_examples=4, seed=1)
