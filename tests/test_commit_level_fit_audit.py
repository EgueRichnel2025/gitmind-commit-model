"""Tests for bounded commit-level serialization coverage audit."""

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from scripts.audit_commit_level_fit import audit_split


class _UnusedTokenizer:
    pass


def _write_fixture(root: Path) -> None:
    split = root / "train"
    split.mkdir(parents=True)
    rows = [
        # Complete one-chunk commit: exact fit.
        ("a", 0, 0, 1),
        # One file split into two chunks: definite rejection.
        ("b", 1, 0, 2),
        ("b", 1, 0, 2),
        # Two one-chunk files: ambiguous combined fit.
        ("c", 2, 0, 2),
        ("c", 2, 1, 2),
        # Incomplete multi-chunk commit after repair: must remain ambiguous.
        ("d", 3, 0, 2),
    ]
    table = pa.table(
        {
            "commit_id": [row[0] for row in rows],
            "source_row_index": pa.array([row[1] for row in rows], type=pa.int64()),
            "file_section_index": pa.array([row[2] for row in rows], type=pa.int32()),
            "chunk_count": pa.array([row[3] for row in rows], type=pa.int32()),
        }
    )
    pq.write_table(table, split / "part-00000.parquet")


def test_audit_split_reports_exact_and_bounded_coverage(tmp_path: Path) -> None:
    _write_fixture(tmp_path)

    report = audit_split(tmp_path, "train")

    assert report["commits"] == 4
    assert report["observed_chunks"] == 6
    assert report["commits_with_chunk_metadata_mismatch"] == 1
    assert report["exact_fit_single_chunk"] == 1
    assert report["definitely_too_long_single_file"] == 1
    assert report["ambiguous_multi_file"] == 2
    assert report["fit_count_lower_bound"] == 1
    assert report["fit_count_upper_bound"] == 3
