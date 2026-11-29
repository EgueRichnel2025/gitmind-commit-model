import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gitmind_commit_model.training.parquet_data import (
    ParquetMapDataset,
    ParquetStream,
    inspect_shards,
)


def write_shard(folder, name, values, row_group_size=2):
    folder.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {
            "input_ids": [[value, value + 1] for value in values],
            "labels": [[value + 2] for value in values],
        }
    )
    pq.write_table(table, folder / name, row_group_size=row_group_size)


def test_inspect_shards_counts_row_groups(tmp_path):
    write_shard(tmp_path, "a.parquet", [1, 2, 3])
    descriptors, total = inspect_shards(tmp_path)
    assert total == 3
    assert len(descriptors) == 2


def test_stream_honors_limit_without_losing_rows(tmp_path):
    write_shard(tmp_path, "a.parquet", list(range(20)), row_group_size=2)
    stream = ParquetStream(tmp_path, shuffle_buffer=5, limit=7)
    rows = list(stream)
    assert len(rows) == 7
    observed = {tuple(row["input_ids"]) for row in rows}
    assert len(observed) == 7
    assert observed <= {(value, value + 1) for value in range(20)}


def test_map_dataset_supports_random_access_and_limit(tmp_path):
    write_shard(tmp_path, "a.parquet", list(range(6)), row_group_size=2)
    dataset = ParquetMapDataset(tmp_path, limit=4)
    assert len(dataset) == 4
    assert dataset[0] == {"input_ids": [0, 1], "labels": [2]}
    assert dataset[-1] == {"input_ids": [3, 4], "labels": [5]}
    with pytest.raises(IndexError):
        _ = dataset[4]


def test_empty_directory_fails_clearly(tmp_path):
    with pytest.raises(FileNotFoundError, match="No Parquet shards"):
        ParquetStream(tmp_path)


def test_stream_changes_order_between_epochs_without_losing_rows(tmp_path):
    values = list(range(80))
    write_shard(tmp_path, "a.parquet", values, row_group_size=4)
    stream = ParquetStream(tmp_path, shuffle_buffer=7, seed=123)

    stream.set_epoch(0)
    epoch_zero = [tuple(row["input_ids"]) for row in stream]
    stream.set_epoch(1)
    epoch_one = [tuple(row["input_ids"]) for row in stream]

    expected = {(value, value + 1) for value in values}
    assert len(epoch_zero) == len(values)
    assert len(epoch_one) == len(values)
    assert set(epoch_zero) == expected
    assert set(epoch_one) == expected
    assert len(set(epoch_zero)) == len(values)
    assert len(set(epoch_one)) == len(values)
    assert epoch_zero != epoch_one


def test_stream_same_epoch_is_reproducible(tmp_path):
    write_shard(tmp_path, "a.parquet", list(range(40)), row_group_size=4)
    stream = ParquetStream(tmp_path, shuffle_buffer=6, seed=99)

    stream.set_epoch(3)
    first = [tuple(row["input_ids"]) for row in stream]
    second = [tuple(row["input_ids"]) for row in stream]

    assert first == second


def test_stream_rejects_invalid_epoch(tmp_path):
    write_shard(tmp_path, "a.parquet", [1, 2, 3])
    stream = ParquetStream(tmp_path)
    with pytest.raises(ValueError, match="non-negative integer"):
        stream.set_epoch(-1)
    with pytest.raises(ValueError, match="non-negative integer"):
        stream.set_epoch(1.5)
