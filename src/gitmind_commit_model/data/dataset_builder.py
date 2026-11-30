"""Tokenize CommitChronicle records into reproducible Parquet examples."""

from __future__ import annotations

import array
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from gitmind_commit_model.data.chunking import (
    TokenizerProtocol,
    chunk_commit_record,
    pack_commit_record,
)
from gitmind_commit_model.data.filtering import (
    FILTERED_FILE_SECTION_PREFIX,
    filter_commit_record,
)
from gitmind_commit_model.data.real_commit_experiment import (
    find_personal_data_file_sections,
    find_personal_data_patterns,
    find_secret_patterns,
)
from gitmind_commit_model.data.records import build_commit_record

EXAMPLE_SCHEMA = pa.schema(
    [
        pa.field("example_id", pa.string(), nullable=False),
        pa.field("commit_id", pa.string(), nullable=False),
        pa.field("source_row_index", pa.int64(), nullable=False),
        pa.field("repository", pa.string(), nullable=False),
        pa.field("commit_hash", pa.string(), nullable=False),
        pa.field("language", pa.string(), nullable=False),
        pa.field("license", pa.string(), nullable=False),
        pa.field("file_path", pa.string(), nullable=False),
        pa.field("change_type", pa.string(), nullable=False),
        pa.field("file_section_index", pa.int32(), nullable=False),
        pa.field("chunk_index", pa.int32(), nullable=False),
        pa.field("chunk_count", pa.int32(), nullable=False),
        pa.field("source_length", pa.int32(), nullable=False),
        pa.field("target_length", pa.int32(), nullable=False),
        pa.field("input_ids", pa.list_(pa.int32()), nullable=False),
        pa.field("labels", pa.list_(pa.int32()), nullable=False),
    ]
)


def stable_commit_id(commit_hash: str) -> str:
    """Create a global identity from the immutable Git commit object hash.

    A Git object hash identifies the same commit regardless of which
    repository contains it. Scoping this identity by repository would allow
    duplicated fork commits to cross dataset partitions undetected.
    """
    normalized_hash = commit_hash.strip().casefold()
    if not normalized_hash:
        raise ValueError("commit_hash must not be empty.")
    raw = f"git-commit\0{normalized_hash}".encode()
    return hashlib.sha256(raw).hexdigest()


def stable_input_signature(input_ids: list[int] | tuple[int, ...]) -> str:
    """Fingerprint an exact input token sequence for cross-split isolation."""
    token_array = array.array("i", (int(token_id) for token_id in input_ids))
    if token_array.itemsize != 4:
        raise RuntimeError("Input signatures require 32-bit signed integers.")
    if sys.byteorder != "little":
        token_array.byteswap()
    return hashlib.blake2b(token_array.tobytes(), digest_size=16).hexdigest()


def stable_example_id(commit_id: str, chunk_index: int) -> str:
    """Create a stable identity for a chunk."""
    raw = f"{commit_id}\0{chunk_index}".encode()
    return hashlib.sha256(raw).hexdigest()


def prepare_commit_examples(
    row: Any,
    tokenizer: TokenizerProtocol,
    *,
    source_row_index: int,
    max_source_tokens: int = 512,
    overlap_tokens: int = 32,
    max_target_tokens: int = 128,
    chunking_strategy: str = "per_file_token_windows",
    filtering_counts: Counter[str] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Convert a source row into model examples using the selected supervision strategy."""
    if not isinstance(row, dict):
        return [], "invalid_row"

    repository = str(row.get("repo") or "").strip()
    commit_hash = str(row.get("hash") or "").strip()
    if not repository or not commit_hash:
        return [], "missing_commit_identity"

    record = build_commit_record(row)
    if record is None:
        return [], "invalid_record_or_unsupported_license"

    # Credential scanning runs across the complete record before any file is
    # filtered, so a low-signal file cannot hide a leaked secret.
    secret_categories = find_secret_patterns(record)
    if secret_categories:
        if filtering_counts is not None:
            for category in secret_categories:
                filtering_counts[f"rejected_secret:{category}"] += 1
        return [], "potential_sensitive_content"

    # Personal data in a target cannot be removed without changing the label.
    target_personal_data = find_personal_data_patterns(record.target_message)
    if target_personal_data:
        if filtering_counts is not None:
            for category in target_personal_data:
                filtering_counts[f"rejected_target_personal_data:{category}"] += 1
        return [], "personal_data_in_target"

    personal_data_sections = find_personal_data_file_sections(record)
    filtering = filter_commit_record(
        record,
        additional_exclusion_reasons=personal_data_sections,
    )
    if filtering_counts is not None:
        for category, count in filtering.removed_by_reason.items():
            filtering_counts[f"{FILTERED_FILE_SECTION_PREFIX}{category}"] += count
    if filtering.record is None:
        return [], filtering.rejection_reason or "no_substantive_file_sections"
    record = filtering.record

    target_ids = tokenizer.encode(record.target_message, add_special_tokens=True)
    if not target_ids:
        return [], "empty_target"
    if len(target_ids) > max_target_tokens:
        return [], "target_too_long"

    try:
        if chunking_strategy == "per_file_token_windows":
            chunks = chunk_commit_record(
                record,
                tokenizer,
                max_source_tokens=max_source_tokens,
                overlap_tokens=overlap_tokens,
            )
        elif chunking_strategy == "commit_level_fit_only":
            packed = pack_commit_record(
                record,
                tokenizer,
                max_source_tokens=max_source_tokens,
            )
            if packed is None:
                return [], "commit_exceeds_source_token_budget"
            chunks = [packed]
        else:
            raise ValueError(f"Unknown chunking strategy: {chunking_strategy}")
    except (AssertionError, ValueError):
        return [], "chunking_error"

    if not chunks:
        return [], "no_chunks"

    commit_id = stable_commit_id(commit_hash)
    examples = []
    for chunk in chunks:
        # The chunker already encoded and budget-checked this exact input text.
        # Reuse its token IDs instead of tokenizing every chunk a second time.
        input_ids = list(chunk.input_ids)
        if not input_ids or len(input_ids) > max_source_tokens:
            return [], "source_token_budget_violation"
        if len(input_ids) != chunk.input_token_count:
            return [], "source_token_count_mismatch"

        examples.append(
            {
                "example_id": stable_example_id(commit_id, chunk.chunk_index),
                "commit_id": commit_id,
                "source_row_index": source_row_index,
                "repository": repository,
                "commit_hash": commit_hash,
                "language": record.language or "unknown",
                "license": record.license,
                "file_path": chunk.file_path,
                "change_type": chunk.change_type,
                "file_section_index": chunk.file_section_index,
                "chunk_index": chunk.chunk_index,
                "chunk_count": chunk.chunk_count,
                "source_length": len(input_ids),
                "target_length": len(target_ids),
                "input_ids": input_ids,
                "labels": list(target_ids),
            }
        )

    return examples, None


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically persist a JSON state file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except BaseException:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise


def write_parquet_shard(
    records: list[dict[str, Any]],
    *,
    split_directory: Path,
    part_index: int,
) -> dict[str, Any]:
    """Atomically write one non-empty Parquet shard."""
    if not records:
        raise ValueError("Refusing to write an empty Parquet shard.")

    split_directory.mkdir(parents=True, exist_ok=True)
    name = f"part-{part_index:05d}.parquet"
    destination = split_directory / name
    temporary = split_directory / f".{name}.{os.getpid()}.tmp"
    table = pa.Table.from_pylist(records, schema=EXAMPLE_SCHEMA)

    try:
        pq.write_table(
            table,
            temporary,
            compression="zstd",
            use_dictionary=["repository", "language", "license", "change_type"],
            row_group_size=8192,
        )
        with temporary.open("r+b") as stream:
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise

    digest = hashlib.sha256()
    with destination.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)

    return {
        "file": name,
        "rows": table.num_rows,
        "bytes": destination.stat().st_size,
        "sha256": digest.hexdigest(),
    }


def validate_parquet_shard(path: Path, expected_rows: int | None = None) -> dict[str, int]:
    """Check the schema and physical row count of a shard."""
    parquet = pq.ParquetFile(path)
    if not parquet.schema_arrow.equals(EXAMPLE_SCHEMA, check_metadata=False):
        raise ValueError(f"Unexpected schema in {path}.")
    rows = parquet.metadata.num_rows
    if expected_rows is not None and rows != expected_rows:
        raise ValueError(f"Expected {expected_rows} rows, got {rows}.")
    return {
        "rows": rows,
        "row_groups": parquet.metadata.num_row_groups,
        "bytes": path.stat().st_size,
    }


def remove_uncommitted_shards(
    split_directory: Path,
    committed_parts: list[dict[str, Any]],
) -> None:
    """Remove incomplete and orphan shards not referenced by durable state."""
    split_directory.mkdir(parents=True, exist_ok=True)
    committed = {part["filename"] for part in committed_parts}
    for path in split_directory.iterdir():
        if path.name.endswith(".tmp"):
            path.unlink(missing_ok=True)
        elif path.name.startswith("part-") and path.suffix == ".parquet":
            if path.name not in committed:
                path.unlink(missing_ok=True)


def rejection_summary(reasons: Counter[str]) -> dict[str, int]:
    """Return stable rejection statistics."""
    return dict(sorted(reasons.items()))
