"""Read-only exact cross-split leakage audit for processed Parquet datasets."""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import sqlite3
import struct
import sys
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SPLITS = ("train", "validation", "test")
REQUIRED_COLUMNS = ("repository", "commit_hash", "input_ids", "labels")
SCHEMA_VERSION = 1


def token_sequence_bytes(token_ids: Iterable[int]) -> bytes:
    """Encode token IDs as canonical little-endian signed int32 values."""
    values = array.array("i", (int(token_id) for token_id in token_ids))
    if values.itemsize != 4:
        raise RuntimeError("This platform does not provide 32-bit signed C integers.")
    if sys.byteorder != "little":
        values.byteswap()
    return values.tobytes()


def input_fingerprint(input_ids: Iterable[int]) -> bytes:
    """Fingerprint an exact input token sequence with BLAKE2b-128."""
    return hashlib.blake2b(token_sequence_bytes(input_ids), digest_size=16).digest()


def input_target_fingerprint(
    input_ids: Iterable[int],
    labels: Iterable[int],
) -> bytes:
    """Fingerprint exact input and target sequences with length-prefixed bytes."""
    input_bytes = token_sequence_bytes(input_ids)
    label_bytes = token_sequence_bytes(labels)
    digest = hashlib.blake2b(digest_size=16)
    digest.update(struct.pack("<Q", len(input_bytes)))
    digest.update(input_bytes)
    digest.update(struct.pack("<Q", len(label_bytes)))
    digest.update(label_bytes)
    return digest.digest()


def _create_registry(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE input_signatures (
            digest BLOB NOT NULL,
            split TEXT NOT NULL,
            occurrences INTEGER NOT NULL,
            PRIMARY KEY (digest, split)
        ) WITHOUT ROWID;

        CREATE TABLE pair_signatures (
            digest BLOB NOT NULL,
            split TEXT NOT NULL,
            occurrences INTEGER NOT NULL,
            PRIMARY KEY (digest, split)
        ) WITHOUT ROWID;

        CREATE TABLE raw_commit_locations (
            commit_hash TEXT NOT NULL,
            repository TEXT NOT NULL,
            split TEXT NOT NULL,
            occurrences INTEGER NOT NULL,
            PRIMARY KEY (commit_hash, repository, split)
        ) WITHOUT ROWID;

        CREATE TABLE repository_locations (
            repository TEXT NOT NULL,
            split TEXT NOT NULL,
            occurrences INTEGER NOT NULL,
            PRIMARY KEY (repository, split)
        ) WITHOUT ROWID;
        """
    )


def _upsert_counts(
    connection: sqlite3.Connection,
    table: str,
    columns: tuple[str, ...],
    counts: Counter[tuple[Any, ...]],
) -> None:
    if not counts:
        return
    key_columns = ", ".join(columns)
    placeholders = ", ".join("?" for _ in columns)
    sql = (
        f"INSERT INTO {table}({key_columns}, occurrences) "
        f"VALUES({placeholders}, ?) "
        "ON CONFLICT DO UPDATE SET "
        "occurrences = occurrences + excluded.occurrences"
    )
    connection.executemany(
        sql,
        [(*key, count) for key, count in counts.items()],
    )
    counts.clear()


def _accumulate_signatures(
    connection: sqlite3.Connection,
    table: str,
) -> dict[str, Any]:
    """Aggregate exact signatures shared by multiple splits, with bounded memory."""
    cursor = connection.execute(
        f"SELECT digest, split, occurrences FROM {table} ORDER BY digest, split"
    )
    combinations: Counter[str] = Counter()
    occurrences_by_split: Counter[str] = Counter()
    shared_signatures = 0
    current_digest: bytes | None = None
    split_occurrences: dict[str, int] = {}

    def finalize_group() -> None:
        nonlocal shared_signatures
        if len(split_occurrences) < 2:
            return
        shared_signatures += 1
        names = sorted(split_occurrences)
        combinations["+".join(names)] += 1
        for split_name, count in split_occurrences.items():
            occurrences_by_split[split_name] += count

    for digest, split, occurrences in cursor:
        digest = bytes(digest)
        if current_digest is not None and digest != current_digest:
            finalize_group()
            split_occurrences = {}
        current_digest = digest
        split_occurrences[str(split)] = int(occurrences)

    if current_digest is not None:
        finalize_group()

    return {
        "distinct_signatures_shared_across_splits": shared_signatures,
        "signature_combinations": dict(sorted(combinations.items())),
        "example_occurrences_by_split": dict(sorted(occurrences_by_split.items())),
    }


def _accumulate_commit_overlaps(connection: sqlite3.Connection) -> dict[str, Any]:
    cursor = connection.execute(
        """
        SELECT commit_hash, repository, split, occurrences
        FROM raw_commit_locations
        ORDER BY commit_hash, repository, split
        """
    )
    shared_hashes = 0
    cross_repository_hashes = 0
    combinations: Counter[str] = Counter()
    occurrences_by_split: Counter[str] = Counter()
    repository_pairs: Counter[str] = Counter()
    top_shared: list[dict[str, Any]] = []
    current_hash: str | None = None
    repositories: set[str] = set()
    split_occurrences: Counter[str] = Counter()

    def finalize_group() -> None:
        nonlocal shared_hashes, cross_repository_hashes
        if len(split_occurrences) > 1:
            shared_hashes += 1
            names = sorted(split_occurrences)
            combinations["+".join(names)] += 1
            for split_name, count in split_occurrences.items():
                occurrences_by_split[split_name] += count
            pair_names = sorted(repositories)
            if len(pair_names) == 2:
                repository_pairs[" | ".join(pair_names)] += 1
            if len(top_shared) < 100:
                top_shared.append(
                    {
                        "commit_hash": current_hash,
                        "repositories": pair_names[:20],
                        "splits": names,
                        "example_occurrences_by_split": dict(split_occurrences),
                    }
                )
        if len(repositories) > 1:
            cross_repository_hashes += 1

    for commit_hash, repository, split, occurrences in cursor:
        commit_hash = str(commit_hash)
        if current_hash is not None and commit_hash != current_hash:
            finalize_group()
            repositories = set()
            split_occurrences = Counter()
        current_hash = commit_hash
        repositories.add(str(repository))
        split_occurrences[str(split)] += int(occurrences)

    if current_hash is not None:
        finalize_group()

    return {
        "distinct_hashes_shared_across_splits": shared_hashes,
        "distinct_hashes_present_in_multiple_repositories": cross_repository_hashes,
        "hash_split_combinations": dict(sorted(combinations.items())),
        "example_occurrences_by_split": dict(sorted(occurrences_by_split.items())),
        "top_overlaps": top_shared,
    }


def _count_repository_overlaps(connection: sqlite3.Connection) -> dict[str, Any]:
    rows = connection.execute(
        """
        SELECT repository, GROUP_CONCAT(split, '+') AS split_names
        FROM repository_locations
        GROUP BY repository
        HAVING COUNT(DISTINCT split) > 1
        ORDER BY repository
        """
    )
    overlaps = [{"repository": row[0], "splits": row[1]} for row in rows]
    return {
        "repositories_shared_across_splits": len(overlaps),
        "sample": overlaps[:100],
    }


def audit_dataset(
    dataset_root: Path,
    output_dir: Path,
    *,
    batch_size: int = 8_192,
    flush_every: int = 50_000,
) -> dict[str, Any]:
    """Audit all three processed splits without modifying their Parquet files."""
    try:
        import pyarrow.parquet as pq
    except ImportError as error:
        raise SystemExit(
            'Install experiment dependencies with: python -m pip install -e ".[experiment]"'
        ) from error

    root = dataset_root.expanduser().resolve()
    destination = output_dir.expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Dataset directory does not exist: {root}")
    try:
        destination.relative_to(root)
    except ValueError:
        pass
    else:
        raise ValueError("Audit output must be outside the dataset directory.")
    if batch_size < 1 or flush_every < 1:
        raise ValueError("batch_size and flush_every must be positive.")

    shard_paths = {split: sorted((root / split).glob("*.parquet")) for split in SPLITS}
    missing_splits = [split for split, paths in shard_paths.items() if not paths]
    if missing_splits:
        raise FileNotFoundError(
            f"No Parquet shards found for split(s): {', '.join(missing_splits)}"
        )

    destination.mkdir(parents=True, exist_ok=True)
    database_path = destination / "leakage_audit.sqlite3"
    if database_path.exists():
        raise FileExistsError(
            f"Audit database already exists: {database_path}. Use a fresh output directory."
        )

    connection = sqlite3.connect(database_path, timeout=60)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    connection.execute("PRAGMA temp_store=FILE")
    connection.execute("PRAGMA busy_timeout=60000")
    _create_registry(connection)

    split_statistics: dict[str, dict[str, int]] = {}
    input_counts: Counter[tuple[bytes, str]] = Counter()
    pair_counts: Counter[tuple[bytes, str]] = Counter()
    commit_counts: Counter[tuple[str, str, str]] = Counter()
    repository_counts: Counter[tuple[str, str]] = Counter()
    examples_since_flush = 0

    def flush() -> None:
        nonlocal examples_since_flush
        with connection:
            _upsert_counts(
                connection,
                "input_signatures",
                ("digest", "split"),
                input_counts,
            )
            _upsert_counts(
                connection,
                "pair_signatures",
                ("digest", "split"),
                pair_counts,
            )
            _upsert_counts(
                connection,
                "raw_commit_locations",
                ("commit_hash", "repository", "split"),
                commit_counts,
            )
            _upsert_counts(
                connection,
                "repository_locations",
                ("repository", "split"),
                repository_counts,
            )
        examples_since_flush = 0

    try:
        for split in SPLITS:
            split_examples = 0
            paths = shard_paths[split]
            for shard_path in paths:
                parquet = pq.ParquetFile(shard_path)
                missing_columns = set(REQUIRED_COLUMNS) - set(parquet.schema_arrow.names)
                if missing_columns:
                    raise ValueError(f"{shard_path} is missing columns: {sorted(missing_columns)}")
                for batch in parquet.iter_batches(
                    batch_size=batch_size,
                    columns=list(REQUIRED_COLUMNS),
                ):
                    columns = batch.to_pydict()
                    for repository, commit_hash, input_ids, labels in zip(
                        columns["repository"],
                        columns["commit_hash"],
                        columns["input_ids"],
                        columns["labels"],
                        strict=True,
                    ):
                        if not repository or not commit_hash:
                            raise ValueError(f"Missing repository or commit hash in {shard_path}.")
                        if input_ids is None or labels is None:
                            raise ValueError(f"Null token sequence in {shard_path}.")

                        repository_name = str(repository).strip().casefold()
                        commit_hash_value = str(commit_hash).strip().casefold()
                        if not repository_name or not commit_hash_value:
                            raise ValueError(f"Empty repository or commit hash in {shard_path}.")

                        input_bytes = token_sequence_bytes(input_ids)
                        label_bytes = token_sequence_bytes(labels)
                        input_digest = hashlib.blake2b(input_bytes, digest_size=16).digest()
                        pair_hasher = hashlib.blake2b(digest_size=16)
                        pair_hasher.update(struct.pack("<Q", len(input_bytes)))
                        pair_hasher.update(input_bytes)
                        pair_hasher.update(struct.pack("<Q", len(label_bytes)))
                        pair_hasher.update(label_bytes)
                        pair_digest = pair_hasher.digest()

                        input_counts[(input_digest, split)] += 1
                        pair_counts[(pair_digest, split)] += 1
                        commit_counts[(commit_hash_value, repository_name, split)] += 1
                        repository_counts[(repository_name, split)] += 1

                        split_examples += 1
                        examples_since_flush += 1
                        if examples_since_flush >= flush_every:
                            flush()

            split_statistics[split] = {
                "shards_scanned": len(paths),
                "examples_scanned": split_examples,
            }
            print(f"{split}: {len(paths):,} shards, {split_examples:,} examples audited.")

        flush()
        input_summary = _accumulate_signatures(connection, "input_signatures")
        pair_summary = _accumulate_signatures(connection, "pair_signatures")
        commit_summary = _accumulate_commit_overlaps(connection)
        repository_summary = _count_repository_overlaps(connection)

        dataset_revision = None
        manifest_path = root / "manifest.json"
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            dataset_metadata = manifest.get("dataset", {})
            if isinstance(dataset_metadata, dict):
                dataset_revision = dataset_metadata.get("revision")

        report = {
            "schema_version": SCHEMA_VERSION,
            "audited_at_utc": datetime.now(UTC).isoformat(),
            "dataset_root": str(root),
            "dataset_revision": dataset_revision,
            "source_data_modified": False,
            "training_authorized": False,
            "splits": split_statistics,
            "cross_split": {
                "exact_input_signatures": input_summary,
                "exact_input_target_signatures": pair_summary,
                "raw_git_commit_hashes": commit_summary,
                "repositories": repository_summary,
            },
            "fingerprinting": {
                "algorithm": "BLAKE2b-128",
                "token_encoding": "little-endian signed int32",
                "input": "hash of exact input_ids bytes",
                "input_target": (
                    "hash of uint64-length-prefixed input_ids bytes followed by "
                    "uint64-length-prefixed labels bytes"
                ),
                "normalization": "none; exact token IDs only",
                "limitations": [
                    "Exact equality does not detect semantically equivalent code.",
                    "Near-duplicate similarity is not computed.",
                    "Fingerprint matches are strong hashes, not collision proofs.",
                ],
            },
        }
        report_path = destination / "leakage_report.json"
        temporary_path = destination / ".leakage_report.json.tmp"
        temporary_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(report_path)
        return report
    finally:
        connection.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit exact commit, diff and target leakage across dataset splits."
    )
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        required=True,
        help="Processed dataset root containing train/, validation/ and test/.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="New directory outside the dataset for SQLite and JSON audit output.",
    )
    parser.add_argument("--batch-size", type=int, default=8_192)
    parser.add_argument("--flush-every", type=int, default=50_000)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = audit_dataset(
        args.dataset_dir,
        args.output_dir,
        batch_size=args.batch_size,
        flush_every=args.flush_every,
    )
    print("=" * 72)
    print("GITMIND COMMIT MODEL — EXACT LEAKAGE AUDIT")
    print("=" * 72)
    print(json.dumps(report["cross_split"], indent=2, ensure_ascii=False))
    print("Rapport :", args.output_dir / "leakage_report.json")


if __name__ == "__main__":
    main()
