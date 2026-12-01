#!/usr/bin/env python3
"""Build a disk-backed commit-level view from the repaired chunk dataset.

DuckDB hash-partitions each split on commit_id, then groups one bounded bucket
at a time under a strict memory cap. Only train/validation are accepted; the
test split is never scanned.
"""
from __future__ import annotations

import argparse
import json
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

REQUIRED_COLUMNS = {
    "example_id", "commit_id", "source_row_index", "repository", "commit_hash",
    "language", "license", "file_path", "change_type", "file_section_index",
    "chunk_index", "chunk_count", "source_length", "target_length",
    "input_ids", "labels",
}


def sql_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def write_progress(progress_path: Path, payload: dict[str, Any]) -> None:
    """Atomically publish the latest progress snapshot for external monitors."""
    progress_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = progress_path.with_suffix(progress_path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(progress_path)


def execute_with_progress(
    con: duckdb.DuckDBPyConnection,
    query: str,
    *,
    split: str,
    phase: str,
    progress_path: Path,
    overall_start_percent: float = 0.0,
    overall_span_percent: float = 100.0,
    elapsed_offset_seconds: float = 0.0,
    interval_seconds: float = 5.0,
) -> None:
    """Execute a blocking query while polling DuckDB's native progress API.

    DuckDB executes the query on a worker thread; query_progress() is polled
    from the calling thread. Overall progress maps this query into a larger
    multi-phase build, so each bucket contributes to one split-wide percentage.
    """
    finished = threading.Event()
    errors: list[BaseException] = []
    started = time.monotonic()

    def run_query() -> None:
        try:
            con.execute(query)
        except BaseException as exc:
            errors.append(exc)
        finally:
            finished.set()

    def snapshot(status: str, percent: float | None) -> dict[str, Any]:
        elapsed = elapsed_offset_seconds + time.monotonic() - started
        overall = None
        if percent is not None:
            overall = overall_start_percent + overall_span_percent * percent / 100.0
        return {
            "schema_version": 1,
            "split": split,
            "phase": phase,
            "status": status,
            "query_progress_percent": round(percent, 2) if percent is not None else None,
            "overall_progress_percent": round(overall, 2) if overall is not None else None,
            "elapsed_seconds": round(elapsed, 1),
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        }

    print(f"[{split}] {phase}: démarrage du suivi DuckDB.", flush=True)
    write_progress(progress_path, snapshot("running", None))
    worker = threading.Thread(
        target=run_query,
        name=f"duckdb-{split}-query",
        daemon=False,
    )
    worker.start()

    while not finished.wait(interval_seconds):
        percent: float | None = None
        try:
            raw_progress = con.query_progress()
            if raw_progress is not None and raw_progress >= 0:
                percent = max(0.0, min(100.0, float(raw_progress)))
        except Exception:
            percent = None

        state = snapshot("running", percent)
        write_progress(progress_path, state)
        elapsed = state["elapsed_seconds"]
        overall = state["overall_progress_percent"]
        if percent is None or overall is None:
            print(
                f"[{split}] {phase}: progression non fournie par DuckDB "
                f"| elapsed={elapsed:.0f}s",
                flush=True,
            )
        elif percent >= 99.9:
            width = 24
            filled = min(width, int(overall * width / 100))
            bar = "█" * filled + "░" * (width - filled)
            print(
                f"[{split}] [{bar}] {overall:5.1f}% "
                f"| {phase}: finalisation des fichiers Parquet | elapsed={elapsed:.0f}s",
                flush=True,
            )
        else:
            width = 24
            filled = min(width, int(overall * width / 100))
            bar = "█" * filled + "░" * (width - filled)
            print(
                f"[{split}] [{bar}] {overall:5.1f}% "
                f"| {phase} ({percent:4.1f}%) | elapsed={elapsed:.0f}s",
                flush=True,
            )

    worker.join()
    if errors:
        state = snapshot("failed", None)
        state["error"] = repr(errors[0])
        write_progress(progress_path, state)
        raise errors[0]

    state = snapshot("completed", 100.0)
    write_progress(progress_path, state)
    print(
        f"[{split}] {phase}: étape terminée "
        f"| progression globale={state['overall_progress_percent']:.1f}% "
        f"| elapsed={state['elapsed_seconds']:.0f}s",
        flush=True,
    )



def build_split(
    con: duckdb.DuckDBPyConnection,
    source_root: Path,
    output_root: Path,
    split: str,
    memory_limit: str,
    bucket_count: int = 64,
) -> dict[str, Any]:
    source_dir = source_root / split
    output_dir = output_root / split
    work_dir = output_root / ".work" / split
    partition_root = work_dir / "buckets"
    if bucket_count < 2 or bucket_count > 256:
        raise ValueError("bucket_count must be between 2 and 256")

    parquet_glob = str(source_dir / "*.parquet")
    if not list(source_dir.glob("*.parquet")):
        raise FileNotFoundError(f"No Parquet shards in {source_dir}")

    existing_outputs = (
        list(output_dir.glob("part-*.parquet")) if output_dir.exists() else []
    )
    if existing_outputs or (output_dir / "report.json").exists():
        raise FileExistsError(f"Refusing to overwrite existing split output: {output_dir}")

    work_already_exists = work_dir.exists()
    if work_already_exists and not partition_root.is_dir():
        raise FileExistsError(
            f"Work directory exists without reusable buckets: {work_dir}"
        )
    work_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = work_dir / "duckdb_temp"
    temp_dir.mkdir(parents=True, exist_ok=True)

    # Ensure the final output folder exists independently of DuckDB's spill path.
    output_dir.mkdir(parents=True, exist_ok=True)
    build_started = time.monotonic()
    progress_path = output_root / ".progress.json"

    con.execute(f"SET memory_limit = {sql_string(memory_limit)}")
    con.execute(f"SET temp_directory = {sql_string(str(temp_dir))}")
    con.execute("SET threads = 2")
    con.execute("SET preserve_insertion_order = false")
    con.execute("SET enable_progress_bar = true")
    con.execute("SET enable_progress_bar_print = false")
    con.execute(
        f"CREATE OR REPLACE VIEW source_rows AS "
        f"SELECT * FROM read_parquet({sql_string(parquet_glob)}, union_by_name=true)"
    )

    columns = {row[0] for row in con.execute("DESCRIBE source_rows").fetchall()}
    missing = sorted(REQUIRED_COLUMNS - columns)
    if missing:
        raise ValueError(f"Missing source columns in {split}: {missing}")

    source_rows = int(con.execute("SELECT count(*) FROM source_rows").fetchone()[0])
    print(
        f"[{split}] Source scanned: {source_rows:,} rows. "
        f"DuckDB memory cap={memory_limit}; buckets={bucket_count}.",
        flush=True,
    )

    bucket_dirs = sorted(
        partition_root.glob("_bucket=*"),
        key=lambda item: int(item.name.split("=", maxsplit=1)[1]),
    )
    if work_already_exists:
        # Reuse a complete, already-materialized partition stage after a later
        # stage failed. Verify row conservation before trusting the buckets.
        bucket_ids = [
            int(bucket.name.split("=", maxsplit=1)[1]) for bucket in bucket_dirs
        ]
        if (
            not bucket_dirs
            or len(bucket_dirs) > bucket_count
            or any(bucket_id < 0 or bucket_id >= bucket_count for bucket_id in bucket_ids)
            or any(not list(bucket.glob("*.parquet")) for bucket in bucket_dirs)
        ):
            raise RuntimeError(
                f"Cannot resume {split}: invalid bucket inventory "
                f"({len(bucket_dirs)} non-empty of {bucket_count} possible buckets)"
            )
        partition_glob = str(partition_root / "**" / "*.parquet")
        partition_rows = int(
            con.execute(
                f"SELECT count(*) FROM read_parquet({sql_string(partition_glob)}, "
                "hive_partitioning=true)"
            ).fetchone()[0]
        )
        if partition_rows != source_rows:
            raise RuntimeError(
                f"Partition row conservation failed for {split}: "
                f"source={source_rows}, partitioned={partition_rows}"
            )
        print(
            f"[{split}] Reusing {len(bucket_dirs)} existing buckets "
            f"({partition_rows:,} rows conserved); skipping partition COPY.",
            flush=True,
        )
    else:
        con.execute(f"SET partitioned_write_max_open_files = {bucket_count}")
        partition_query = (
            f"COPY (SELECT *, (hash(commit_id) % {bucket_count})::INTEGER AS _bucket "
            f"FROM source_rows) TO {sql_string(str(partition_root))} "
            "(FORMAT PARQUET, PARTITION_BY (_bucket), COMPRESSION ZSTD)"
        )
        print(
            f"[{split}] Partitionnement initial en {bucket_count} buckets hashés...",
            flush=True,
        )
        execute_with_progress(
            con,
            partition_query,
            split=split,
            phase="Partitionnement des lignes par commit_id",
            progress_path=progress_path,
            overall_start_percent=0.0,
            overall_span_percent=15.0,
            elapsed_offset_seconds=0.0,
        )
        bucket_dirs = sorted(
            partition_root.glob("_bucket=*"),
            key=lambda item: int(item.name.split("=", maxsplit=1)[1]),
        )
        bucket_ids = [
            int(bucket.name.split("=", maxsplit=1)[1]) for bucket in bucket_dirs
        ]
        if (
            not bucket_dirs
            or len(bucket_dirs) > bucket_count
            or any(bucket_id < 0 or bucket_id >= bucket_count for bucket_id in bucket_ids)
        ):
            raise RuntimeError(
                f"Invalid partition inventory for {split}: "
                f"{len(bucket_dirs)} non-empty buckets, expected up to {bucket_count}"
            )

    con.execute("DROP VIEW source_rows")
    output_dir.mkdir(parents=True, exist_ok=True)

    grouped_query = """
    WITH grouped AS (
        SELECT
            commit_id,
            first(commit_hash) AS commit_hash,
            first(repository) AS repository,
            first(language) AS language,
            first(license) AS license,
            min(chunk_count)::INTEGER AS min_chunk_count,
            max(chunk_count)::INTEGER AS max_chunk_count,
            count(*)::INTEGER AS observed_chunk_count,
            count(DISTINCT chunk_index)::INTEGER AS distinct_chunk_indices,
            min(chunk_index)::INTEGER AS min_chunk_index,
            max(chunk_index)::INTEGER AS max_chunk_index,
            count(DISTINCT to_json(labels))::INTEGER AS distinct_target_count,
            count(DISTINCT coalesce(commit_hash, '<NULL>'))::INTEGER AS commit_hash_variants,
            count(DISTINCT coalesce(repository, '<NULL>'))::INTEGER AS repository_variants,
            count(DISTINCT coalesce(language, '<NULL>'))::INTEGER AS language_variants,
            count(DISTINCT coalesce(license, '<NULL>'))::INTEGER AS license_variants,
            sum(source_length)::BIGINT AS total_source_tokens,
            -- One ordered aggregate carries every per-chunk field. This avoids
            -- repeating the same external ORDER BY for each parallel list.
            list(
                struct_pack(
                    chunk_index := chunk_index,
                    source_row_index := source_row_index,
                    example_id := example_id,
                    input_ids := input_ids,
                    labels := labels,
                    source_length := source_length,
                    target_length := target_length,
                    file_path := file_path,
                    change_type := change_type,
                    file_section_index := file_section_index
                )
                ORDER BY chunk_index, source_row_index, example_id
            ) AS ordered_chunks,
            list_distinct(list(labels)) AS target_variants
        FROM source_rows
        GROUP BY commit_id
    )
    SELECT
        commit_id,
        commit_hash,
        repository,
        language,
        license,
        CASE WHEN min_chunk_count = max_chunk_count AND min_chunk_count > 0
             THEN min_chunk_count ELSE max_chunk_count END::INTEGER AS declared_chunk_count,
        observed_chunk_count,
        list_transform(ordered_chunks, lambda c: c.chunk_index)::INTEGER[] AS chunk_indices,
        (
            min_chunk_count = max_chunk_count
            AND min_chunk_count > 0
            AND observed_chunk_count = min_chunk_count
            AND distinct_chunk_indices = observed_chunk_count
            AND min_chunk_index = 0
            AND max_chunk_index = min_chunk_count - 1
        ) AS is_complete,
        (
            min_chunk_count = max_chunk_count
            AND min_chunk_count > 0
            AND observed_chunk_count = min_chunk_count
            AND distinct_chunk_indices = observed_chunk_count
            AND min_chunk_index = 0
            AND max_chunk_index = min_chunk_count - 1
            AND distinct_target_count = 1
            AND commit_hash_variants = 1
            AND repository_variants = 1
            AND language_variants = 1
            AND license_variants = 1
        ) AS is_trainable,
        coalesce(nullif(concat_ws(';',
            CASE WHEN min_chunk_count <> max_chunk_count OR min_chunk_count <= 0
                 THEN 'inconsistent_chunk_count' END,
            CASE WHEN distinct_chunk_indices <> observed_chunk_count
                 THEN 'duplicate_chunk_index' END,
            CASE WHEN NOT (
                min_chunk_count = max_chunk_count
                AND min_chunk_count > 0
                AND observed_chunk_count = min_chunk_count
                AND distinct_chunk_indices = observed_chunk_count
                AND min_chunk_index = 0
                AND max_chunk_index = min_chunk_count - 1
            ) THEN 'missing_or_out_of_order_chunks' END,
            CASE WHEN distinct_target_count <> 1
                 THEN 'multiple_target_variants' END,
            CASE WHEN commit_hash_variants <> 1
                   OR repository_variants <> 1
                   OR language_variants <> 1
                   OR license_variants <> 1
                 THEN 'inconsistent_commit_metadata' END
        ), ''), 'ok') AS integrity_status,
        total_source_tokens,
        list_transform(ordered_chunks, lambda c: c.input_ids) AS input_ids,
        CASE WHEN distinct_target_count = 1
             THEN (list_extract(ordered_chunks, 1)).labels
             ELSE []::INTEGER[] END AS labels,
        target_variants,
        list_transform(ordered_chunks, lambda c: c.example_id) AS chunk_example_ids,
        list_transform(ordered_chunks, lambda c: c.source_row_index) AS chunk_source_row_indices,
        list_transform(ordered_chunks, lambda c: c.source_length) AS chunk_source_lengths,
        list_transform(ordered_chunks, lambda c: c.target_length) AS chunk_target_lengths,
        list_transform(ordered_chunks, lambda c: c.file_path) AS chunk_file_paths,
        list_transform(ordered_chunks, lambda c: c.change_type) AS chunk_change_types,
        list_transform(ordered_chunks, lambda c: c.file_section_index) AS chunk_file_section_indices
    FROM grouped
    """

    group_progress_span = 85.0
    output_files = 0
    for bucket_index, bucket_dir in enumerate(bucket_dirs):
        bucket_id = int(bucket_dir.name.split("=", maxsplit=1)[1])
        bucket_glob = str(bucket_dir / "*.parquet")
        con.execute(
            f"CREATE OR REPLACE VIEW source_rows AS "
            f"SELECT * FROM read_parquet({sql_string(bucket_glob)}, union_by_name=true)"
        )
        target = output_dir / f"part-{bucket_id:05d}.parquet"
        bucket_phase = f"Regroupement bucket {bucket_index + 1}/{len(bucket_dirs)}"
        output_dir.mkdir(parents=True, exist_ok=True)
        overall_start = 15.0 + group_progress_span * bucket_index / len(bucket_dirs)
        overall_span = group_progress_span / len(bucket_dirs)
        execute_with_progress(
            con,
            f"COPY ({grouped_query}) TO {sql_string(str(target))} "
            "(FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 2048)",
            split=split,
            phase=bucket_phase,
            progress_path=progress_path,
            overall_start_percent=overall_start,
            overall_span_percent=overall_span,
            elapsed_offset_seconds=time.monotonic() - build_started,
        )
        con.execute("DROP VIEW source_rows")
        output_files += 1

    print(f"[{split}] All buckets written; checking conservation and integrity...", flush=True)
    output_glob = str(output_dir / "part-*.parquet")
    out = con.execute(
        f"""
        SELECT
            count(*)::BIGINT AS output_commits,
            coalesce(sum(observed_chunk_count), 0)::BIGINT AS grouped_input_rows,
            count_if(is_complete)::BIGINT AS complete_commits,
            count_if(NOT is_complete)::BIGINT AS incomplete_commits,
            count_if(is_trainable)::BIGINT AS trainable_commits,
            count_if(NOT is_trainable)::BIGINT AS non_trainable_commits,
            count_if(integrity_status LIKE '%multiple_target_variants%')::BIGINT AS target_variant_commits,
            count_if(integrity_status LIKE '%inconsistent_commit_metadata%')::BIGINT AS metadata_inconsistent_commits
        FROM read_parquet({sql_string(output_glob)})
        """
    ).fetchone()
    keys = (
        "output_commits", "grouped_input_rows", "complete_commits",
        "incomplete_commits", "trainable_commits", "non_trainable_commits",
        "target_variant_commits", "metadata_inconsistent_commits",
    )
    stats = dict(zip(keys, map(int, out)))
    conservation = stats["grouped_input_rows"] == source_rows
    if not conservation:
        raise RuntimeError(
            f"Row conservation failed for {split}: "
            f"source={source_rows}, grouped={stats['grouped_input_rows']}"
        )

    report: dict[str, Any] = {
        "split": split,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_dir": str(source_dir),
        "source_rows": source_rows,
        "output_rows": stats["grouped_input_rows"],
        "output_files": output_files,
        "bucket_count_requested": bucket_count,
        "bucket_count_written": len(bucket_dirs),
        "partition_method": f"duckdb_hash(commit_id) modulo {bucket_count}",
        "resumed_existing_partitions": work_already_exists,
        **{key: value for key, value in stats.items() if key != "grouped_input_rows"},
        "row_conservation": conservation,
        "test_split_read": False,
        "training_authorized": False,
        "memory_limit": memory_limit,
        "engine": f"DuckDB {duckdb.__version__}",
    }
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    write_progress(
        progress_path,
        {
            "schema_version": 1,
            "split": split,
            "phase": "Validation finale",
            "status": "completed",
            "query_progress_percent": 100.0,
            "overall_progress_percent": 100.0,
            "elapsed_seconds": round(time.monotonic() - build_started, 1),
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        },
    )
    shutil.rmtree(work_dir, ignore_errors=True)
    print(
        f"[{split}] DONE: {stats['output_commits']:,} commits; "
        f"complete={stats['complete_commits']:,}; incomplete={stats['incomplete_commits']:,}; "
        f"trainable={stats['trainable_commits']:,}; conserved={conservation}; "
        f"output_files={output_files}",
        flush=True,
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--splits", nargs="+", choices=("train", "validation"), default=("train", "validation"))
    parser.add_argument("--memory-limit", default="2GB")
    parser.add_argument("--bucket-count", type=int, default=64)
    args = parser.parse_args()

    if args.output_root.exists() and not args.output_root.is_dir():
        raise FileExistsError(f"Output path is not a directory: {args.output_root}")
    args.output_root.mkdir(parents=True, exist_ok=True)
    reports: dict[str, Any] = {}
    manifest_path = args.output_root / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        reports.update({r["split"]: r for r in manifest.get("reports", [])})
    else:
        manifest = {
            "schema_version": 1,
            "source_dataset": "commit_chronicle_f4_repaired",
            "grouping": "one row per commit; chunks ordered by chunk_index",
            "bucket_count": args.bucket_count,
            "partition_key": "DuckDB hash(commit_id) modulo bucket_count",
            "test_split_read": False,
            "training_authorized": False,
            "reports": [],
        }

    # DuckDB cannot change temp_directory after a connection has executed a
    # query. Each split therefore gets a fresh connection with its own workdir.
    for split in args.splits:
        con = duckdb.connect()
        try:
            report = build_split(
                con, args.source_root, args.output_root, split, args.memory_limit,
                bucket_count=args.bucket_count,
            )
        finally:
            con.close()
        reports[split] = report
        manifest["reports"] = [reports[name] for name in sorted(reports)]
        manifest["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        manifest_path.write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
