import pyarrow as pa
import pyarrow.parquet as pq

from scripts.audit_processed_quality import audit_processed_quality


def _write_split(root, split, rows):
    folder = root / split
    folder.mkdir(parents=True)
    table = pa.Table.from_pylist(
        rows,
        schema=pa.schema(
            [
                pa.field("language", pa.string()),
                pa.field("license", pa.string()),
                pa.field("file_path", pa.string()),
                pa.field("change_type", pa.string()),
                pa.field("source_length", pa.int32()),
                pa.field("target_length", pa.int32()),
                pa.field("chunk_count", pa.int32()),
                pa.field("input_ids", pa.list_(pa.int32())),
                pa.field("labels", pa.list_(pa.int32())),
            ]
        ),
    )
    pq.write_table(table, folder / "part-00000.parquet", row_group_size=2)


def _row(index, language="Python"):
    return {
        "language": language,
        "license": "MIT License",
        "file_path": "src/main.py",
        "change_type": "MODIFIED",
        "source_length": 510 + index,
        "target_length": 20 + index,
        "chunk_count": 2,
        "input_ids": [index, index + 1],
        "labels": [4, 5],
    }


def test_processed_quality_audit_samples_all_splits_without_raw_content(tmp_path):
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    _write_split(dataset, "train", [_row(i) for i in range(6)])
    _write_split(dataset, "validation", [_row(i, "Java") for i in range(6)])
    _write_split(dataset, "test", [_row(i, "Rust") for i in range(6)])

    report = audit_processed_quality(dataset, sample_per_row_group=2)

    assert set(report["split_reports"]) == {"train", "validation", "test"}
    assert report["languages_seen_across_splits"] == ["Java", "Python", "Rust"]
    for split in ("train", "validation", "test"):
        stats = report["split_reports"][split]
        assert stats["examples_sampled"] == 6
        assert stats["source_length_violations_over_512"] == 3
        assert stats["target_length_violations_over_128"] == 0
        assert stats["file_extensions"] == {".py": 6}
    assert report["source_code_or_commit_messages_saved"] is False


def test_processed_quality_audit_refuses_missing_split(tmp_path):
    import pytest

    dataset = tmp_path / "dataset"
    dataset.mkdir()
    _write_split(dataset, "train", [_row(1)])
    _write_split(dataset, "validation", [_row(1)])
    with pytest.raises(FileNotFoundError, match="test"):
        audit_processed_quality(dataset)
