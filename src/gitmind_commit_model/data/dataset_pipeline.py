from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from collections import Counter
from itertools import islice
from pathlib import Path
from typing import Any

from datasets import IterableDataset

from gitmind_commit_model.data.dataset_builder import (
    atomic_write_json,
    prepare_commit_examples,
    remove_uncommitted_shards,
    stable_commit_id,
    stable_input_signature,
    validate_parquet_shard,
    write_parquet_shard,
)
from gitmind_commit_model.data.filtering import FILTERED_FILE_SECTION_PREFIX
from gitmind_commit_model.data.real_commit_experiment import FastTokenizerAdapter


def _json_safe(value: Any) -> Any:
    """Convert common Hugging Face stream-state values to JSON-compatible data."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "item"):
        return _json_safe(value.item())
    if hasattr(value, "tolist"):
        return _json_safe(value.tolist())
    raise TypeError(f"Unsupported value in streaming checkpoint: {type(value).__name__}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class DatasetBuildLock:
    """Prevent two builders from mutating the same output directory."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.token = uuid.uuid4().hex

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {"pid": os.getpid(), "token": self.token},
            separators=(",", ":"),
        ).encode("utf-8")
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as error:
            try:
                owner = self.path.read_text(encoding="utf-8")
            except OSError:
                owner = "unreadable lock metadata"
            raise RuntimeError(
                f"Another dataset build may own {self.path}: {owner}. "
                "Verify the recorded process is stopped before removing a stale lock."
            ) from error

        try:
            os.write(descriptor, payload)
            os.fsync(descriptor)
        except BaseException:
            os.close(descriptor)
            self.path.unlink(missing_ok=True)
            raise
        else:
            os.close(descriptor)

    def release(self) -> None:
        if not self.path.exists():
            return
        try:
            owner = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if owner.get("token") == self.token:
            self.path.unlink(missing_ok=True)


def filter_cross_split_input_examples(
    examples: list[dict[str, Any]],
    *,
    split: str,
    known_signature_splits: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, str], int, int]:
    """Keep exact inputs in their first official split, retaining target variants."""
    kept_examples: list[dict[str, Any]] = []
    new_signatures: dict[str, str] = {}
    commits_before = {str(example["commit_id"]) for example in examples}
    skipped_examples = 0

    for example in examples:
        signature = stable_input_signature(example["input_ids"])
        assigned_split = known_signature_splits.get(signature)
        if assigned_split is not None and assigned_split != split:
            skipped_examples += 1
            continue
        kept_examples.append(example)
        new_signatures[signature] = split

    commits_after = {str(example["commit_id"]) for example in kept_examples}
    commits_without_examples = len(commits_before - commits_after)
    return kept_examples, new_signatures, skipped_examples, commits_without_examples


class DatasetBuildRegistry:
    """SQLite source of truth for stream cursors, repositories and durable shards."""

    def __init__(self, database_path: Path, fingerprint: str) -> None:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self.path = database_path
        self.connection = sqlite3.connect(database_path, timeout=60)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA busy_timeout=60000")
        self._initialize(fingerprint)

    def _initialize(self, fingerprint: str) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS build_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS split_state (
                split TEXT PRIMARY KEY,
                rows_examined INTEGER NOT NULL DEFAULT 0,
                next_part INTEGER NOT NULL DEFAULT 0,
                stream_state_json TEXT,
                completed INTEGER NOT NULL DEFAULT 0,
                accepted_commits INTEGER NOT NULL DEFAULT 0,
                examples_written INTEGER NOT NULL DEFAULT 0,
                duplicate_commits INTEGER NOT NULL DEFAULT 0,
                cross_split_rows_skipped INTEGER NOT NULL DEFAULT 0,
                rejected_json TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS repositories (
                repository_key TEXT PRIMARY KEY,
                repository TEXT NOT NULL,
                assigned_split TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS commits (
                commit_id TEXT PRIMARY KEY,
                repository_key TEXT NOT NULL,
                split TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS input_signatures (
                input_signature TEXT PRIMARY KEY,
                split TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_input_signatures_split
                ON input_signatures(split);
            CREATE TABLE IF NOT EXISTS shards (
                split TEXT NOT NULL,
                part_index INTEGER NOT NULL,
                filename TEXT NOT NULL,
                rows INTEGER NOT NULL,
                bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                first_source_row INTEGER NOT NULL,
                last_source_row INTEGER NOT NULL,
                PRIMARY KEY (split, part_index),
                UNIQUE (split, filename)
            );
            """
        )
        existing = self.connection.execute(
            "SELECT value FROM build_meta WHERE key='fingerprint'"
        ).fetchone()
        if existing is None:
            with self.connection:
                self.connection.execute(
                    "INSERT INTO build_meta(key, value) VALUES('fingerprint', ?)",
                    (fingerprint,),
                )
        elif existing["value"] != fingerprint:
            raise ValueError(
                "The output directory belongs to a different dataset/model configuration. "
                "Use a fresh output directory or restore the matching configuration."
            )

    def close(self) -> None:
        self.connection.close()

    def split_state(self, split: str) -> dict[str, Any]:
        self.connection.execute("INSERT OR IGNORE INTO split_state(split) VALUES(?)", (split,))
        row = self.connection.execute(
            "SELECT * FROM split_state WHERE split=?", (split,)
        ).fetchone()
        state = dict(row)
        state["stream_state"] = (
            json.loads(state.pop("stream_state_json")) if state.get("stream_state_json") else None
        )
        state["rejected"] = json.loads(state.pop("rejected_json"))
        state["completed"] = bool(state["completed"])
        return state

    def assigned_split(self, repository_key: str) -> str | None:
        row = self.connection.execute(
            "SELECT assigned_split FROM repositories WHERE repository_key=?",
            (repository_key,),
        ).fetchone()
        return str(row["assigned_split"]) if row else None

    def repository_assignments(self) -> dict[str, str]:
        rows = self.connection.execute(
            "SELECT repository_key, assigned_split FROM repositories"
        ).fetchall()
        return {str(row["repository_key"]): str(row["assigned_split"]) for row in rows}

    def known_commit(self, commit_id: str) -> bool:
        return (
            self.connection.execute(
                "SELECT 1 FROM commits WHERE commit_id=?", (commit_id,)
            ).fetchone()
            is not None
        )

    def existing_commit_ids(self, commit_ids: list[str]) -> set[str]:
        existing: set[str] = set()
        for offset in range(0, len(commit_ids), 500):
            batch = commit_ids[offset : offset + 500]
            if not batch:
                continue
            placeholders = ",".join("?" for _ in batch)
            rows = self.connection.execute(
                f"SELECT commit_id FROM commits WHERE commit_id IN ({placeholders})",
                batch,
            ).fetchall()
            existing.update(str(row["commit_id"]) for row in rows)
        return existing

    def input_signature_splits(self, signatures: list[str]) -> dict[str, str]:
        """Return the first assigned split for known exact input signatures."""
        existing: dict[str, str] = {}
        for offset in range(0, len(signatures), 500):
            batch = signatures[offset : offset + 500]
            if not batch:
                continue
            placeholders = ",".join("?" for _ in batch)
            rows = self.connection.execute(
                "SELECT input_signature, split FROM input_signatures "
                f"WHERE input_signature IN ({placeholders})",
                batch,
            ).fetchall()
            existing.update({str(row["input_signature"]): str(row["split"]) for row in rows})
        return existing

    def committed_parts(self, split: str) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM shards WHERE split=? ORDER BY part_index", (split,)
        ).fetchall()
        return [dict(row) for row in rows]

    def validate_committed_parts(self, split: str, directory: Path) -> None:
        parts = self.committed_parts(split)
        expected_indexes = list(range(len(parts)))
        actual_indexes = [part["part_index"] for part in parts]
        if actual_indexes != expected_indexes:
            raise ValueError(f"Non-contiguous shard sequence in split {split}.")
        for part in parts:
            path = directory / part["filename"]
            if not path.is_file():
                raise FileNotFoundError(f"Committed Parquet shard is missing: {path}")
            info = validate_parquet_shard(path, expected_rows=part["rows"])
            if info["bytes"] != part["bytes"]:
                raise ValueError(f"Parquet shard size changed: {path}")
            if _sha256_file(path) != part["sha256"]:
                raise ValueError(f"Parquet shard checksum mismatch: {path}")

    def commit_batch(
        self,
        *,
        split: str,
        split_directory: Path,
        part_index: int,
        examples: list[dict[str, Any]],
        repositories: dict[str, str],
        commit_ids: dict[str, str],
        input_signatures: dict[str, str],
        rows_examined: int,
        stream_state: dict[str, Any],
        completed: bool,
        accepted_commits: int,
        duplicate_commits: int,
        cross_split_rows_skipped: int,
        rejected: Counter[str],
        first_source_row: int,
        last_source_row: int,
    ) -> dict[str, Any] | None:
        """Write shard, then atomically commit shard metadata and stream state in SQLite."""
        shard_metadata = None
        if examples:
            shard_metadata = write_parquet_shard(
                examples, split_directory=split_directory, part_index=part_index
            )

        try:
            with self.connection:
                for key, repository in repositories.items():
                    existing = self.connection.execute(
                        "SELECT assigned_split FROM repositories WHERE repository_key=?",
                        (key,),
                    ).fetchone()
                    if existing is not None and existing["assigned_split"] != split:
                        raise RuntimeError(
                            f"Repository assignment changed during build: {repository}"
                        )
                    self.connection.execute(
                        "INSERT OR IGNORE INTO repositories("
                        "repository_key, repository, assigned_split) VALUES(?, ?, ?)",
                        (key, repository, split),
                    )

                for commit_id, repository_key in commit_ids.items():
                    self.connection.execute(
                        "INSERT OR IGNORE INTO commits(commit_id, repository_key, split) "
                        "VALUES(?, ?, ?)",
                        (commit_id, repository_key, split),
                    )

                self.connection.executemany(
                    "INSERT OR IGNORE INTO input_signatures(input_signature, split) VALUES(?, ?)",
                    list(input_signatures.items()),
                )

                if shard_metadata is not None:
                    self.connection.execute(
                        """
                        INSERT INTO shards(
                            split, part_index, filename, rows, bytes, sha256,
                            first_source_row, last_source_row
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            split,
                            part_index,
                            shard_metadata["file"],
                            shard_metadata["rows"],
                            shard_metadata["bytes"],
                            shard_metadata["sha256"],
                            first_source_row,
                            last_source_row,
                        ),
                    )

                self.connection.execute(
                    """
                    UPDATE split_state
                    SET rows_examined=?, next_part=?, stream_state_json=?, completed=?,
                        accepted_commits=accepted_commits+?,
                        examples_written=examples_written+?,
                        duplicate_commits=duplicate_commits+?,
                        cross_split_rows_skipped=cross_split_rows_skipped+?,
                        rejected_json=?
                    WHERE split=?
                    """,
                    (
                        rows_examined,
                        part_index + (1 if shard_metadata else 0),
                        json.dumps(_json_safe(stream_state), separators=(",", ":")),
                        int(completed),
                        accepted_commits,
                        len(examples),
                        duplicate_commits,
                        cross_split_rows_skipped,
                        json.dumps(dict(rejected), sort_keys=True),
                        split,
                    ),
                )
        except BaseException:
            if shard_metadata is not None:
                (split_directory / shard_metadata["file"]).unlink(missing_ok=True)
            raise

        return shard_metadata

    def write_manifest(self, output_directory: Path, metadata: dict[str, Any]) -> None:
        """Rebuild manifests from the committed SQLite registry."""
        split_summaries: dict[str, Any] = {}
        for row in self.connection.execute("SELECT * FROM split_state ORDER BY split").fetchall():
            split = row["split"]
            parts = self.committed_parts(split)
            split_summaries[split] = {
                "completed": bool(row["completed"]),
                "rows_examined": row["rows_examined"],
                "accepted_commits": row["accepted_commits"],
                "examples_written": row["examples_written"],
                "duplicate_commits": row["duplicate_commits"],
                "cross_split_rows_skipped": row["cross_split_rows_skipped"],
                "rejected": {
                    key: value
                    for key, value in json.loads(row["rejected_json"]).items()
                    if not key.startswith(FILTERED_FILE_SECTION_PREFIX)
                },
                "filtered_file_sections": {
                    key[len(FILTERED_FILE_SECTION_PREFIX) :]: value
                    for key, value in json.loads(row["rejected_json"]).items()
                    if key.startswith(FILTERED_FILE_SECTION_PREFIX)
                },
                "shards": parts,
            }

        overlaps = self.connection.execute(
            """
            SELECT repository_key, COUNT(DISTINCT assigned_split) AS split_count
            FROM repositories GROUP BY repository_key HAVING split_count > 1
            """
        ).fetchall()
        if overlaps:
            raise AssertionError("Repository leakage detected across output partitions.")

        expected_splits = metadata.get("expected_splits", list(split_summaries))
        cross_split_rows_skipped = sum(
            item["cross_split_rows_skipped"] for item in split_summaries.values()
        )
        cross_split_input_examples_skipped = sum(
            json.loads(row["rejected_json"]).get("cross_split_duplicate_input_examples", 0)
            for row in self.connection.execute("SELECT rejected_json FROM split_state").fetchall()
        )
        cross_split_input_commits_skipped = sum(
            json.loads(row["rejected_json"]).get("cross_split_duplicate_input_commits", 0)
            for row in self.connection.execute("SELECT rejected_json FROM split_state").fetchall()
        )
        manifest = {
            "schema_version": 1,
            "dataset": metadata,
            "complete": bool(expected_splits)
            and all(
                split_summaries.get(name, {}).get("completed", False) for name in expected_splits
            ),
            "repository_partition_overlaps": len(overlaps),
            "cross_split_rows_skipped_total": cross_split_rows_skipped,
            "cross_split_input_examples_skipped_total": (cross_split_input_examples_skipped),
            "cross_split_input_commits_skipped_total": (cross_split_input_commits_skipped),
            "splits": split_summaries,
        }
        atomic_write_json(output_directory / "manifest.json", manifest)


def build_dataset_split(
    *,
    stream: IterableDataset,
    tokenizer: FastTokenizerAdapter,
    split: str,
    registry: DatasetBuildRegistry,
    output_directory: Path,
    metadata: dict[str, Any],
    max_source_tokens: int,
    overlap_tokens: int,
    max_target_tokens: int,
    chunking_strategy: str = "per_file_token_windows",
    checkpoint_every: int = 5_000,
    max_rows: int | None = None,
    progress_every: int = 1_000,
    stream_start_row: int = 0,
) -> dict[str, Any]:
    """Build one split using a deterministic row offset rather than fragile iterator state."""
    if checkpoint_every < 1 or progress_every < 1:
        raise ValueError("Checkpoint and progress intervals must be positive.")
    if max_rows is not None and max_rows < 1:
        raise ValueError("max_rows must be positive.")

    state = registry.split_state(split)
    split_directory = output_directory / split
    parts = registry.committed_parts(split)
    remove_uncommitted_shards(split_directory, parts)
    registry.validate_committed_parts(split, split_directory)

    if state["completed"]:
        print(f"{split}: déjà terminé ({state['rows_examined']:,} lignes).")
        return state

    rows_examined = int(state["rows_examined"])
    if stream_start_row < 0 or stream_start_row > rows_examined:
        raise ValueError("stream_start_row must be between 0 and rows_examined.")
    next_part = int(state["next_part"])
    rejected = Counter(state["rejected"])
    accepted_commits = 0
    duplicate_commits = 0
    cross_split_rows_skipped = 0
    repository_assignment_cache = registry.repository_assignments()

    # A pre-positioned source stream can resume at a later Parquet shard/row group.
    # In that case, only skip the rows between its first source row and the durable
    # registry checkpoint. The default stream_start_row=0 preserves full replay.
    rows_to_skip = rows_examined - stream_start_row
    if rows_to_skip:
        if hasattr(stream, "skip"):
            stream = stream.skip(rows_to_skip)
        else:
            stream = islice(iter(stream), rows_to_skip, None)
    rows_since_checkpoint = 0
    pending_examples: list[dict[str, Any]] = []
    pending_repositories: dict[str, str] = {}
    pending_commits: dict[str, str] = {}
    first_source_row = rows_examined
    last_source_row = rows_examined
    iterator = iter(stream)

    def flush(completed: bool) -> None:
        nonlocal next_part, pending_examples, pending_repositories, pending_commits
        nonlocal accepted_commits, duplicate_commits, cross_split_rows_skipped
        nonlocal rows_since_checkpoint, first_source_row, last_source_row

        existing_commit_ids = registry.existing_commit_ids(list(pending_commits))
        if existing_commit_ids:
            pending_examples = [
                example
                for example in pending_examples
                if example["commit_id"] not in existing_commit_ids
            ]
            for commit_id in existing_commit_ids:
                pending_commits.pop(commit_id, None)
            duplicate_count = len(existing_commit_ids)
            accepted_commits -= duplicate_count
            duplicate_commits += duplicate_count
            rejected["duplicate_commit"] += duplicate_count

        # The official split order is train -> validation -> test. Exact input
        # signatures are assigned to the first split in which they occur.
        # Target variants remain together in that split; only later-split
        # examples with the same exact input are excluded.
        pending_signatures = {
            stable_input_signature(example["input_ids"]) for example in pending_examples
        }
        known_signatures = registry.input_signature_splits(list(pending_signatures))
        (
            pending_examples,
            new_input_signatures,
            skipped_input_examples,
            commits_without_examples,
        ) = filter_cross_split_input_examples(
            pending_examples,
            split=split,
            known_signature_splits=known_signatures,
        )
        if commits_without_examples:
            accepted_commits -= commits_without_examples
            rejected["cross_split_duplicate_input_commits"] += commits_without_examples
        if skipped_input_examples:
            rejected["cross_split_duplicate_input_examples"] += skipped_input_examples

        stream_state = {"source_row_offset": rows_examined}
        shard = registry.commit_batch(
            split=split,
            split_directory=split_directory,
            part_index=next_part,
            examples=pending_examples,
            repositories=pending_repositories,
            commit_ids=pending_commits,
            input_signatures=new_input_signatures,
            rows_examined=rows_examined,
            stream_state=stream_state,
            completed=completed,
            accepted_commits=accepted_commits,
            duplicate_commits=duplicate_commits,
            cross_split_rows_skipped=cross_split_rows_skipped,
            rejected=rejected,
            first_source_row=first_source_row,
            last_source_row=last_source_row,
        )
        if shard:
            print(
                f"{split}: shard {shard['file']} validé "
                f"({shard['rows']:,} exemples, {shard['bytes']:,} octets)."
            )
            next_part += 1
        repository_assignment_cache.update(
            {repository_key: split for repository_key in pending_repositories}
        )
        pending_examples = []
        pending_repositories = {}
        pending_commits = {}
        accepted_commits = 0
        duplicate_commits = 0
        cross_split_rows_skipped = 0
        rows_since_checkpoint = 0
        first_source_row = rows_examined
        last_source_row = rows_examined
        registry.write_manifest(output_directory, metadata)

    while True:
        if max_rows is not None and rows_examined >= max_rows:
            flush(completed=False)
            break
        try:
            row = next(iterator)
        except StopIteration:
            flush(completed=True)
            break

        source_row_index = rows_examined
        rows_examined += 1
        rows_since_checkpoint += 1
        last_source_row = source_row_index

        repository = str(row.get("repo") or "").strip() if isinstance(row, dict) else ""
        if repository:
            repository_key = repository.casefold()
            assigned = repository_assignment_cache.get(repository_key)
            if assigned is None:
                pending_repositories[repository_key] = repository
                assigned = split
            if assigned != split:
                cross_split_rows_skipped += 1
                if rows_since_checkpoint % progress_every == 0:
                    print(
                        f"{split}: {rows_examined:,} lignes, "
                        f"{cross_split_rows_skipped:,} lignes écartées pour séparation par dépôt."
                    )
                if rows_since_checkpoint >= checkpoint_every:
                    flush(completed=False)
                continue

        commit_hash = str(row.get("hash") or "").strip() if isinstance(row, dict) else ""
        if repository and commit_hash:
            commit_id = stable_commit_id(commit_hash)
            if commit_id in pending_commits:
                duplicate_commits += 1
                rejected["duplicate_commit"] += 1
                if rows_since_checkpoint >= checkpoint_every:
                    flush(completed=False)
                continue

        examples, reason = prepare_commit_examples(
            row,
            tokenizer,
            source_row_index=source_row_index,
            max_source_tokens=max_source_tokens,
            overlap_tokens=overlap_tokens,
            max_target_tokens=max_target_tokens,
            chunking_strategy=chunking_strategy,
            filtering_counts=rejected,
        )
        if reason is not None:
            rejected[reason] += 1
        else:
            assert repository and commit_hash
            commit_id = stable_commit_id(commit_hash)
            pending_commits[commit_id] = repository.casefold()
            pending_examples.extend(examples)
            accepted_commits += 1

        if rows_since_checkpoint % progress_every == 0:
            rejected_commits = sum(
                value
                for key, value in rejected.items()
                if not key.startswith(FILTERED_FILE_SECTION_PREFIX)
            )
            filtered_sections = sum(
                value
                for key, value in rejected.items()
                if key.startswith(FILTERED_FILE_SECTION_PREFIX)
            )
            print(
                f"{split}: lignes {rows_examined:,} | "
                f"commits acceptés {accepted_commits:,} (lot) | "
                f"exemples en attente {len(pending_examples):,} | "
                f"commits rejetés {rejected_commits:,} | "
                f"sections filtrées {filtered_sections:,}"
            )
        if rows_since_checkpoint >= checkpoint_every:
            flush(completed=False)

    return registry.split_state(split)


def validate_split_isolation(registry: DatasetBuildRegistry) -> dict[str, int]:
    """Return partition-isolation counts from the global repository registry."""
    rows = registry.connection.execute(
        """
        SELECT assigned_split, COUNT(*) AS repositories
        FROM repositories GROUP BY assigned_split ORDER BY assigned_split
        """
    ).fetchall()
    counts = {str(row["assigned_split"]): int(row["repositories"]) for row in rows}
    overlaps = registry.connection.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT repository_key FROM repositories GROUP BY repository_key
            HAVING COUNT(DISTINCT assigned_split) > 1
        )
        """
    ).fetchone()[0]
    if overlaps:
        raise AssertionError(f"{overlaps} repositories are present in multiple splits.")
    return counts


def ensure_split_predecessors_completed(
    registry: DatasetBuildRegistry, split: str, ordered_splits: list[str]
) -> None:
    """Require earlier source splits to be completed before building this split."""
    if split not in ordered_splits:
        raise ValueError(f"Unknown split: {split}")
    index = ordered_splits.index(split)
    incomplete = [
        previous
        for previous in ordered_splits[:index]
        if not registry.split_state(previous)["completed"]
    ]
    if incomplete:
        raise RuntimeError(
            f"Cannot build {split} before earlier source partitions are complete: "
            f"{', '.join(incomplete)}. This preserves repository-to-split assignments."
        )
