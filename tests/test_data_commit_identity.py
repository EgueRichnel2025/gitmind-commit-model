import pytest

from gitmind_commit_model.data.dataset_builder import stable_commit_id, stable_example_id


def test_commit_identity_is_global_across_repositories() -> None:
    # One Git object hash must identify one commit, even when a fork or mirror
    # exposes that object through a different repository name.
    commit_id = stable_commit_id("a" * 40)
    assert commit_id == stable_commit_id("A" * 40)


def test_commit_identity_is_deterministic_and_not_the_raw_hash() -> None:
    first = stable_commit_id("0123456789abcdef0123456789abcdef01234567")
    second = stable_commit_id("0123456789abcdef0123456789abcdef01234567")
    assert first == second
    assert first != "0123456789abcdef0123456789abcdef01234567"


def test_commit_identity_rejects_empty_hash() -> None:
    with pytest.raises(ValueError, match="commit_hash"):
        stable_commit_id("  ")


def test_example_identity_is_stable_for_the_same_commit_chunk() -> None:
    commit_id = stable_commit_id("a" * 40)
    assert stable_example_id(commit_id, 3) == stable_example_id(commit_id, 3)
    assert stable_example_id(commit_id, 3) != stable_example_id(commit_id, 4)
