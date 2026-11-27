from gitmind_commit_model.data.dataset_builder import stable_input_signature
from gitmind_commit_model.data.dataset_pipeline import DatasetBuildRegistry


def test_input_signature_is_stable_and_matches_audit_fingerprint() -> None:
    from scripts.audit_dataset_leakage import input_fingerprint

    assert stable_input_signature([1, 2, 3]) == stable_input_signature([1, 2, 3])
    assert stable_input_signature([1, 2, 3]) != stable_input_signature([1, 2, 4])
    assert stable_input_signature([1, 2, 3]) == input_fingerprint([1, 2, 3]).hex()


def test_registry_persists_first_split_for_exact_input_signature(tmp_path) -> None:
    registry = DatasetBuildRegistry(tmp_path / "registry.sqlite3", "fingerprint")
    signature = stable_input_signature([11, 22, 33])
    try:
        with registry.connection:
            registry.connection.execute(
                "INSERT INTO input_signatures(input_signature, split) VALUES(?, ?)",
                (signature, "train"),
            )

        assert registry.input_signature_splits([signature]) == {signature: "train"}
        assert registry.input_signature_splits(["unknown"]) == {}
    finally:
        registry.close()


def test_registry_handles_signature_queries_in_batches(tmp_path) -> None:
    registry = DatasetBuildRegistry(tmp_path / "registry.sqlite3", "fingerprint")
    signatures = [stable_input_signature([value]) for value in range(1_005)]
    try:
        with registry.connection:
            registry.connection.executemany(
                "INSERT INTO input_signatures(input_signature, split) VALUES(?, ?)",
                [(signature, "train") for signature in signatures],
            )
        assert registry.input_signature_splits(signatures) == {
            signature: "train" for signature in signatures
        }
    finally:
        registry.close()


def test_cross_split_filter_keeps_all_target_variants_in_first_split() -> None:
    from gitmind_commit_model.data.dataset_pipeline import (
        filter_cross_split_input_examples,
    )

    examples = [
        {"commit_id": "train-a", "input_ids": [1, 2], "labels": [10]},
        {"commit_id": "train-b", "input_ids": [1, 2], "labels": [11]},
        {"commit_id": "train-c", "input_ids": [3], "labels": [12]},
    ]

    kept, signatures, skipped_examples, skipped_commits = filter_cross_split_input_examples(
        examples,
        split="train",
        known_signature_splits={},
    )

    assert kept == examples
    assert len(signatures) == 2
    assert skipped_examples == 0
    assert skipped_commits == 0


def test_cross_split_filter_removes_only_inputs_seen_in_earlier_split() -> None:
    from gitmind_commit_model.data.dataset_pipeline import (
        filter_cross_split_input_examples,
    )

    train_signature = stable_input_signature([1, 2])
    examples = [
        {"commit_id": "commit-a", "input_ids": [1, 2], "labels": [10]},
        {"commit_id": "commit-a", "input_ids": [3, 4], "labels": [11]},
        {"commit_id": "commit-b", "input_ids": [1, 2], "labels": [12]},
    ]

    kept, signatures, skipped_examples, skipped_commits = filter_cross_split_input_examples(
        examples,
        split="validation",
        known_signature_splits={train_signature: "train"},
    )

    assert [example["labels"] for example in kept] == [[11]]
    assert signatures == {stable_input_signature([3, 4]): "validation"}
    assert skipped_examples == 2
    assert skipped_commits == 1


def test_cross_split_filter_keeps_a_commit_with_any_unique_chunk() -> None:
    from gitmind_commit_model.data.dataset_pipeline import (
        filter_cross_split_input_examples,
    )

    known = {stable_input_signature([1]): "train"}
    examples = [
        {"commit_id": "commit-a", "input_ids": [1], "labels": [2]},
        {"commit_id": "commit-a", "input_ids": [3], "labels": [4]},
    ]

    kept, _, skipped_examples, skipped_commits = filter_cross_split_input_examples(
        examples,
        split="test",
        known_signature_splits=known,
    )

    assert len(kept) == 1
    assert kept[0]["input_ids"] == [3]
    assert skipped_examples == 1
    assert skipped_commits == 0


def test_commit_batch_persists_input_signatures_atomically(tmp_path) -> None:
    from collections import Counter

    registry = DatasetBuildRegistry(tmp_path / "registry.sqlite3", "fingerprint")
    signature = stable_input_signature([7, 8, 9])
    try:
        result = registry.commit_batch(
            split="train",
            split_directory=tmp_path / "train",
            part_index=0,
            examples=[],
            repositories={},
            commit_ids={},
            input_signatures={signature: "train"},
            rows_examined=1,
            stream_state={"source_row_offset": 1},
            completed=False,
            accepted_commits=0,
            duplicate_commits=0,
            cross_split_rows_skipped=0,
            rejected=Counter(),
            first_source_row=0,
            last_source_row=0,
        )

        assert result is None
        assert registry.input_signature_splits([signature]) == {signature: "train"}
    finally:
        registry.close()
