from __future__ import annotations

from scripts.evaluate_supervision_strategies import (
    PairedInputDataset,
    _historical_choice,
)


def make_record() -> dict:
    return {
        "commit_id": "commit-1",
        "historical_inputs": [
            {"chunk_index": 0, "input_ids": [11, 12]},
            {"chunk_index": 1, "input_ids": [21, 22, 23]},
        ],
        "commit_input_ids": [31, 32, 33, 34],
        "target_ids": [41, 42],
        "reference": "fix: example",
    }


def test_historical_choice_is_stable_and_in_range() -> None:
    first = _historical_choice("commit-1", 2, 20261130)
    second = _historical_choice("commit-1", 2, 20261130)

    assert first == second
    assert first in (0, 1)
    assert _historical_choice("commit-1", 1, 20261130) == 0


def test_paired_datasets_keep_same_target_and_commit_order() -> None:
    records = [make_record(), {**make_record(), "commit_id": "commit-2"}]
    for record in records:
        record["selected_historical_input_index"] = 1

    historical = PairedInputDataset(records, "historical")
    commit_level = PairedInputDataset(records, "commit_level")

    assert [row["commit_id"] for row in historical.rows] == [
        row["commit_id"] for row in commit_level.rows
    ]
    assert [row["labels"] for row in historical.rows] == [
        row["labels"] for row in commit_level.rows
    ]
    assert historical[0]["input_ids"] == [21, 22, 23]
    assert commit_level[0]["input_ids"] == [31, 32, 33, 34]
