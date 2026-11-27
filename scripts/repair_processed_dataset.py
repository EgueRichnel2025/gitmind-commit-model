"""Build a new dataset from processed Parquet with strict split isolation."""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from gitmind_commit_model.data.dataset_builder import (
    EXAMPLE_SCHEMA,
    stable_commit_id,
    stable_example_id,
    stable_input_signature,
    write_parquet_shard,
)
from gitmind_commit_model.data.dataset_pipeline import (
    filter_cross_split_input_examples,
)

SPLITS = ("train", "validation", "test")
BATCH_SIZE = 8_192
OUTPUT_SHARD_ROWS = 100_000


def _fetch(
    connection: sqlite3.Connection,
    table: str,
    key_column: str,
    value_columns: tuple[str, ...],
    keys: list[str],
) -> dict[str, tuple[str, ...]]:
    result: dict[str, tuple[str, ...]] = {}
    columns = ", ".join((key_column, *value_columns))
    for offset in range(0, len(keys), 400):
        batch = keys[offset : offset + 400]
        if not batch:
            continue
        placeholders = ",".join("?" for _ in batch)
        rows = connection.execute(
            f"SELECT {columns} FROM {table} WHERE {key_column} IN ({placeholders})",
            batch,
        ).fetchall()
        result.update({str(row[0]): tuple(str(value) for value in row[1:]) for row in rows})
    return result


def _open_registry(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=60)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    connection.execute("PRAGMA busy_timeout=60000")
    connection.executescript(
        """
        CREATE TABLE repository_assignments (
            repository TEXT PRIMARY KEY,
            split TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE commit_assignments (
            commit_hash TEXT PRIMARY KEY,
            repository TEXT NOT NULL,
            split TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE input_signatures (
            input_signature TEXT PRIMARY KEY,
            split TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE family_assignments (
            family_id TEXT PRIMARY KEY,
            split TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE retained_repositories (
            repository TEXT PRIMARY KEY,
            split TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE retained_commits (
            commit_hash TEXT PRIMARY KEY,
            split TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE skipped_commit_hashes (
            commit_hash TEXT NOT NULL,
            split TEXT NOT NULL,
            reason TEXT NOT NULL,
            PRIMARY KEY (commit_hash, split, reason)
        ) WITHOUT ROWID;
        """
    )
    return connection


def repair_processed_dataset(
    source_dir: Path,
    output_dir: Path,
    *,
    batch_size: int = BATCH_SIZE,
    output_shard_rows: int = OUTPUT_SHARD_ROWS,
    repository_family_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    source = source_dir.expanduser().resolve()
    output = output_dir.expanduser().resolve()
    if not source.is_dir():
        raise FileNotFoundError(source)
    if source == output:
        raise ValueError("Source and output directories must be different.")
    try:
        output.relative_to(source)
    except ValueError:
        pass
    else:
        raise ValueError("Output directory must be outside the source dataset.")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Output directory is not empty: {output}")
    if batch_size < 1 or output_shard_rows < 1:
        raise ValueError("Batch and output shard sizes must be positive.")

    normalized_family_map = {
        str(repository).strip().casefold(): str(family_id).strip()
        for repository, family_id in (repository_family_map or {}).items()
    }
    if any(
        not repository or not family_id for repository, family_id in normalized_family_map.items()
    ):
        raise ValueError("Repository-family map contains empty keys or family IDs.")

    source_manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if not source_manifest.get("complete"):
        raise ValueError("Source dataset must have a complete manifest.")

    paths = {split: sorted((source / split).glob("*.parquet")) for split in SPLITS}
    missing = [split for split, shards in paths.items() if not shards]
    if missing:
        raise FileNotFoundError(f"Missing source partitions: {missing}")

    reference_schema = pq.ParquetFile(paths["train"][0]).schema_arrow
    if not reference_schema.equals(EXAMPLE_SCHEMA, check_metadata=False):
        raise ValueError("Source schema does not match the GitMind example schema.")

    output.mkdir(parents=True, exist_ok=True)
    connection = _open_registry(output / "repair_registry.sqlite3")
    all_stats: dict[str, dict[str, Any]] = {}
    all_shards: dict[str, list[dict[str, Any]]] = {}

    try:
        for split in SPLITS:
            print(f"===== REPAIR {split.upper()} =====", flush=True)
            split_dir = output / split
            split_dir.mkdir(parents=True, exist_ok=True)
            stats: Counter[str] = Counter()
            buffer: list[dict[str, Any]] = []
            shards: list[dict[str, Any]] = []
            part_index = 0

            def flush(
                force: bool = False,
                output_buffer: list[dict[str, Any]] = buffer,
                output_shards: list[dict[str, Any]] = shards,
                destination: Path = split_dir,
            ) -> None:
                nonlocal part_index
                while len(output_buffer) >= output_shard_rows or (force and output_buffer):
                    count = min(output_shard_rows, len(output_buffer))
                    chunk = output_buffer[:count]
                    del output_buffer[:count]
                    output_shards.append(
                        write_parquet_shard(
                            chunk,
                            split_directory=destination,
                            part_index=part_index,
                        )
                    )
                    part_index += 1

            for source_path in paths[split]:
                parquet = pq.ParquetFile(source_path)
                if not parquet.schema_arrow.equals(reference_schema, check_metadata=False):
                    raise ValueError(f"Inconsistent schema: {source_path}")

                for batch in parquet.iter_batches(batch_size=batch_size):
                    rows = batch.to_pylist()
                    stats["source_examples"] += len(rows)

                    normalized: list[tuple[str, str]] = []
                    for row in rows:
                        repository = str(row["repository"]).strip().casefold()
                        commit_hash = str(row["commit_hash"]).strip().casefold()
                        if not repository or not commit_hash:
                            raise ValueError(f"Missing repository or commit hash in {source_path}")
                        normalized.append((repository, commit_hash))

                    repository_keys = sorted({repo for repo, _ in normalized})
                    family_ids = {
                        repository: normalized_family_map.get(repository, repository)
                        for repository in repository_keys
                    }
                    known_families = _fetch(
                        connection,
                        "family_assignments",
                        "family_id",
                        ("split",),
                        sorted(set(family_ids.values())),
                    )
                    known_repositories = _fetch(
                        connection,
                        "repository_assignments",
                        "repository",
                        ("split",),
                        repository_keys,
                    )
                    pending_families: dict[str, str] = {}
                    pending_repositories: dict[str, str] = {}
                    repository_candidates: list[dict[str, Any]] = []
                    candidate_identity: list[tuple[str, str]] = []

                    for row, (repository, commit_hash) in zip(rows, normalized, strict=True):
                        family_id = family_ids[repository]
                        family_split = known_families.get(family_id, (None,))[
                            0
                        ] or pending_families.get(family_id)
                        if family_split is not None and family_split != split:
                            stats["cross_split_repository_family_examples_skipped"] += 1
                            continue
                        pending_families[family_id] = split
                        assigned = known_repositories.get(repository, (None,))[
                            0
                        ] or pending_repositories.get(repository)
                        if assigned is not None and assigned != split:
                            stats["cross_split_repository_examples_skipped"] += 1
                            continue
                        pending_repositories[repository] = split
                        repository_candidates.append(row)
                        candidate_identity.append((repository, commit_hash))

                    commit_keys = sorted({commit_hash for _, commit_hash in candidate_identity})
                    known_commits = _fetch(
                        connection,
                        "commit_assignments",
                        "commit_hash",
                        ("repository", "split"),
                        commit_keys,
                    )
                    pending_commits: dict[str, tuple[str, str]] = {}
                    skipped_hashes: set[str] = set()
                    commit_candidates: list[dict[str, Any]] = []

                    for row, (repository, commit_hash) in zip(
                        repository_candidates, candidate_identity, strict=True
                    ):
                        assigned = known_commits.get(commit_hash) or pending_commits.get(
                            commit_hash
                        )
                        if assigned is not None and assigned != (repository, split):
                            skipped_hashes.add(commit_hash)
                            stats["duplicate_commit_examples_skipped"] += 1
                            if assigned[1] != split:
                                stats["cross_split_duplicate_commit_examples_skipped"] += 1
                            else:
                                stats[
                                    "same_split_duplicate_repository_commit_examples_skipped"
                                ] += 1
                            continue
                        pending_commits[commit_hash] = (repository, split)
                        commit_candidates.append(row)

                    signatures = [
                        stable_input_signature(row["input_ids"]) for row in commit_candidates
                    ]
                    known_signatures = _fetch(
                        connection,
                        "input_signatures",
                        "input_signature",
                        ("split",),
                        sorted(set(signatures)),
                    )
                    (
                        kept,
                        new_signatures,
                        skipped_input_examples,
                        commits_without_examples,
                    ) = filter_cross_split_input_examples(
                        commit_candidates,
                        split=split,
                        known_signature_splits={
                            key: value[0] for key, value in known_signatures.items()
                        },
                    )
                    stats["cross_split_duplicate_input_examples_skipped"] += skipped_input_examples
                    stats["commits_without_retained_examples"] += commits_without_examples

                    with connection:
                        connection.executemany(
                            "INSERT OR IGNORE INTO family_assignments"
                            "(family_id, split) VALUES(?, ?)",
                            list(pending_families.items()),
                        )
                        connection.executemany(
                            "INSERT OR IGNORE INTO repository_assignments"
                            "(repository, split) VALUES(?, ?)",
                            list(pending_repositories.items()),
                        )
                        connection.executemany(
                            "INSERT OR IGNORE INTO commit_assignments"
                            "(commit_hash, repository, split) VALUES(?, ?, ?)",
                            [
                                (commit_hash, repository, assigned_split)
                                for commit_hash, (
                                    repository,
                                    assigned_split,
                                ) in pending_commits.items()
                            ],
                        )
                        connection.executemany(
                            "INSERT OR IGNORE INTO input_signatures"
                            "(input_signature, split) VALUES(?, ?)",
                            list(new_signatures.items()),
                        )
                        if kept:
                            connection.executemany(
                                "INSERT OR IGNORE INTO retained_repositories"
                                "(repository, split) VALUES(?, ?)",
                                [
                                    (str(row["repository"]).strip().casefold(), split)
                                    for row in kept
                                ],
                            )
                            connection.executemany(
                                "INSERT OR IGNORE INTO retained_commits"
                                "(commit_hash, split) VALUES(?, ?)",
                                [
                                    (str(row["commit_hash"]).strip().casefold(), split)
                                    for row in kept
                                ],
                            )

                    for row in kept:
                        commit_id = stable_commit_id(str(row["commit_hash"]))
                        row["commit_id"] = commit_id
                        row["example_id"] = stable_example_id(commit_id, int(row["chunk_index"]))
                    buffer.extend(kept)
                    stats["examples_written"] += len(kept)
                    flush()

                    if stats["source_examples"] % 100_000 < len(rows):
                        print(
                            f"{split}: {stats['source_examples']:,} lus, "
                            f"{stats['examples_written']:,} conservés.",
                            flush=True,
                        )

            flush(force=True)
            stats["accepted_commits"] = connection.execute(
                "SELECT COUNT(*) FROM retained_commits WHERE split=?", (split,)
            ).fetchone()[0]
            stats["duplicate_commit_hashes_skipped"] = connection.execute(
                "SELECT COUNT(*) FROM skipped_commit_hashes WHERE split=?", (split,)
            ).fetchone()[0]
            stats["repositories"] = connection.execute(
                "SELECT COUNT(*) FROM retained_repositories WHERE split=?", (split,)
            ).fetchone()[0]
            stats["output_shards"] = len(shards)
            all_stats[split] = dict(stats)
            all_shards[split] = shards
            print(
                f"{split}: terminé — {stats['examples_written']:,} exemples.",
                flush=True,
            )

        repository_overlaps = connection.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT repository FROM retained_repositories
                GROUP BY repository HAVING COUNT(DISTINCT split) > 1
            )
            """
        ).fetchone()[0]
        if repository_overlaps:
            raise AssertionError(f"Repository leakage remains: {repository_overlaps}")

        retained_repository_splits = {
            str(row[0]): str(row[1])
            for row in connection.execute(
                "SELECT repository, split FROM retained_repositories"
            ).fetchall()
        }
        family_split_members: dict[str, set[str]] = {}
        for repository, assigned_split in retained_repository_splits.items():
            family_id = normalized_family_map.get(repository, repository)
            family_split_members.setdefault(family_id, set()).add(assigned_split)
        family_overlaps = sum(len(splits) > 1 for splits in family_split_members.values())
        if family_overlaps:
            raise AssertionError(f"Repository-family leakage remains: {family_overlaps}")
        dataset = dict(source_manifest.get("dataset", {}))
        dataset.update(
            {
                "commit_identity_policy": "global_git_object_hash_v1",
                "input_signature_split_policy": ("first_official_split_wins_exact_input_v1"),
                "repair_source": str(source),
                "repair_created_at_utc": datetime.now(UTC).isoformat(),
                "training_authorized": False,
                "license_review_required": True,
                "license_review_status": "pending",
                "repository_family_policy": (
                    "shared_git_object_first_official_split_wins"
                    if normalized_family_map
                    else "repository_name_only"
                ),
                "repository_family_count": len(set(normalized_family_map.values())),
            }
        )
        manifest = {
            "schema_version": 1,
            "dataset": dataset,
            "complete": True,
            "repository_partition_overlaps": int(repository_overlaps),
            "repository_family_partition_overlaps": int(family_overlaps),
            "splits": {
                split: {
                    "completed": True,
                    "rows_examined": all_stats[split]["source_examples"],
                    "accepted_commits": all_stats[split]["accepted_commits"],
                    "examples_written": all_stats[split]["examples_written"],
                    "duplicate_commits": all_stats[split]["duplicate_commit_hashes_skipped"],
                    "cross_split_rows_skipped": (
                        all_stats[split].get("cross_split_repository_examples_skipped", 0)
                        + all_stats[split].get("cross_split_repository_family_examples_skipped", 0)
                        + all_stats[split].get("cross_split_duplicate_commit_examples_skipped", 0)
                        + all_stats[split].get("cross_split_duplicate_input_examples_skipped", 0)
                    ),
                    "rejected": {
                        key: value
                        for key, value in all_stats[split].items()
                        if key.endswith("_skipped")
                    },
                    "shards": [
                        {
                            "split": split,
                            "part_index": index,
                            "filename": shard["file"],
                            "rows": shard["rows"],
                            "bytes": shard["bytes"],
                            "sha256": shard["sha256"],
                        }
                        for index, shard in enumerate(all_shards[split])
                    ],
                }
                for split in SPLITS
            },
            "repair": {
                "source_dataset": str(source),
                "source_data_modified": False,
                "exact_commit_hash_deduplication": True,
                "exact_input_deduplication": True,
                "repository_first_split_wins": True,
                "repository_family_first_split_wins": bool(normalized_family_map),
                "repository_family_count": len(set(normalized_family_map.values())),
                "target_variants_kept_in_first_split": True,
                "statistics": all_stats,
                "training_authorized": False,
            },
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (output / "repair_report.json").write_text(
            json.dumps(
                {
                    "created_at_utc": datetime.now(UTC).isoformat(),
                    "source": str(source),
                    "output": str(output),
                    "source_data_modified": False,
                    "training_authorized": False,
                    "repository_partition_overlaps": int(repository_overlaps),
                    "repository_family_partition_overlaps": int(family_overlaps),
                    "repository_family_count": len(set(normalized_family_map.values())),
                    "statistics": all_stats,
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        return manifest
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Repair processed Parquet split leakage into a new dataset."
    )
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--output-shard-rows", type=int, default=OUTPUT_SHARD_ROWS)
    parser.add_argument(
        "--families-file",
        type=Path,
        help="JSON from extract_repository_families.py; keep each family in one split.",
    )
    args = parser.parse_args()
    family_map: dict[str, str] = {}
    if args.families_file:
        family_report = json.loads(args.families_file.read_text(encoding="utf-8"))
        family_map = family_report.get("repository_to_family", {})
    result = repair_processed_dataset(
        args.source_dir,
        args.output_dir,
        batch_size=args.batch_size,
        output_shard_rows=args.output_shard_rows,
        repository_family_map=family_map,
    )
    print("Repair complete:", args.output_dir / "manifest.json")
    print(
        "Examples retained:",
        sum(split["examples_written"] for split in result["repair"]["statistics"].values()),
    )


if __name__ == "__main__":
    main()
