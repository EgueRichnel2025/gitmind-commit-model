"""Sampled cross-split near-duplicate search over processed token sequences.

The tool reports metadata and similarity scores only. It never writes code
snippets, diffs or target commit messages to the output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SPLITS = ("train", "validation", "test")
SHINGLE_SIZE = 5
SIMHASH_BITS = 64
SIMHASH_BANDS = 8
SIMHASH_BITS_PER_BAND = SIMHASH_BITS // SIMHASH_BANDS
MAX_HAMMING_DISTANCE = 12
MIN_SHINGLE_JACCARD = 0.85
MIN_LENGTH_RATIO = 0.80


def token_shingles(
    token_ids: Iterable[int],
    shingle_size: int = SHINGLE_SIZE,
) -> set[int]:
    """Return stable 64-bit hashes of consecutive token-ID shingles."""
    tokens = [int(token) for token in token_ids]
    if shingle_size < 1:
        raise ValueError("shingle_size must be positive.")
    if len(tokens) < shingle_size:
        return set()
    packed_format = "<" + "i" * shingle_size
    result = set()
    for index in range(len(tokens) - shingle_size + 1):
        payload = struct.pack(
            packed_format,
            *tokens[index : index + shingle_size],
        )
        result.add(
            int.from_bytes(
                hashlib.blake2b(payload, digest_size=8, person=b"gm-shingle").digest(),
                "little",
            )
        )
    return result


def simhash(shingles: set[int]) -> int:
    """Compute a deterministic 64-bit SimHash from shingle hashes."""
    if not shingles:
        return 0
    weights = [0] * SIMHASH_BITS
    for feature in shingles:
        for bit in range(SIMHASH_BITS):
            weights[bit] += 1 if (feature >> bit) & 1 else -1
    signature = 0
    for bit, weight in enumerate(weights):
        if weight >= 0:
            signature |= 1 << bit
    return signature


def hamming_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def jaccard_similarity(left: set[int], right: set[int]) -> float:
    if not left and not right:
        return 1.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def length_ratio(left_length: int, right_length: int) -> float:
    if left_length < 1 or right_length < 1:
        return 0.0
    return min(left_length, right_length) / max(left_length, right_length)


def band_keys(signature: int) -> tuple[tuple[int, int], ...]:
    mask = (1 << SIMHASH_BITS_PER_BAND) - 1
    return tuple(
        (
            band,
            (signature >> (band * SIMHASH_BITS_PER_BAND)) & mask,
        )
        for band in range(SIMHASH_BANDS)
    )


def verify_near_duplicate(
    left_shingles: set[int],
    right_shingles: set[int],
    left_length: int,
    right_length: int,
) -> tuple[bool, float, int, float]:
    """Return threshold decision and exact sample-level similarity metrics."""
    similarity = jaccard_similarity(left_shingles, right_shingles)
    distance = hamming_distance(simhash(left_shingles), simhash(right_shingles))
    ratio = length_ratio(left_length, right_length)
    accepted = (
        distance <= MAX_HAMMING_DISTANCE
        and similarity >= MIN_SHINGLE_JACCARD
        and ratio >= MIN_LENGTH_RATIO
    )
    return accepted, similarity, distance, ratio


def _sample_shard(
    path: Path,
    *,
    split: str,
    batch_size: int,
) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    parquet = pq.ParquetFile(path)
    columns = [
        "repository",
        "commit_hash",
        "language",
        "file_path",
        "input_ids",
    ]
    missing = set(columns) - set(parquet.schema_arrow.names)
    if missing:
        raise ValueError(f"{path} is missing columns: {sorted(missing)}")

    group_count = parquet.metadata.num_row_groups
    selected_groups = sorted({0, group_count // 2, group_count - 1})
    records: list[dict[str, Any]] = []
    for group_index in selected_groups:
        iterator = parquet.iter_batches(
            batch_size=batch_size,
            row_groups=[group_index],
            columns=columns,
        )
        batch = next(iterator, None)
        if batch is None:
            continue
        for row in batch.to_pylist():
            token_ids = [int(value) for value in (row["input_ids"] or [])]
            if len(token_ids) < 32:
                continue
            shingles = token_shingles(token_ids)
            if not shingles:
                continue
            path_value = str(row.get("file_path") or "")
            records.append(
                {
                    "split": split,
                    "repository": str(row.get("repository") or "unknown"),
                    "commit_hash": str(row.get("commit_hash") or "unknown"),
                    "language": str(row.get("language") or "unknown"),
                    "file_extension": Path(path_value).suffix.casefold() or "[no extension]",
                    "token_count": len(token_ids),
                    "shingles": shingles,
                    "simhash": simhash(shingles),
                }
            )
    return records


def audit_near_duplicates(
    dataset_dir: Path,
    *,
    sample_per_row_group: int = 32,
    max_bucket_size: int = 150,
) -> dict[str, Any]:
    """Find candidate near duplicates across splits in a stratified shard sample."""
    if sample_per_row_group < 1 or max_bucket_size < 2:
        raise ValueError("sample_per_row_group and max_bucket_size must be positive.")
    root = dataset_dir.expanduser().resolve()
    sampled: list[dict[str, Any]] = []
    split_counts: Counter[str] = Counter()
    shard_counts: Counter[str] = Counter()

    for split in SPLITS:
        shard_paths = sorted((root / split).glob("*.parquet"))
        if not shard_paths:
            raise FileNotFoundError(f"No shards available for split: {split}")
        for shard_path in shard_paths:
            rows = _sample_shard(
                shard_path,
                split=split,
                batch_size=sample_per_row_group,
            )
            sampled.extend(rows)
            split_counts[split] += len(rows)
            shard_counts[split] += 1

    buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, record in enumerate(sampled):
        for key in band_keys(record["simhash"]):
            buckets[key].append(index)

    candidates: set[tuple[int, int]] = set()
    oversized_buckets = 0
    bucket_pairs_considered = 0
    for members in buckets.values():
        unique_members = sorted(set(members))
        if len(unique_members) > max_bucket_size:
            oversized_buckets += 1
            continue
        for offset, left in enumerate(unique_members):
            for right in unique_members[offset + 1 :]:
                if sampled[left]["split"] == sampled[right]["split"]:
                    continue
                candidates.add((left, right))
        bucket_pairs_considered += len(unique_members) * (len(unique_members) - 1) // 2

    verified: list[dict[str, Any]] = []
    split_pair_counts: Counter[str] = Counter()
    hamming_passes = 0
    jaccard_passes = 0
    distance_histogram: Counter[str] = Counter()
    for left_index, right_index in candidates:
        left = sampled[left_index]
        right = sampled[right_index]
        distance = hamming_distance(left["simhash"], right["simhash"])
        distance_histogram[str(distance)] += 1
        if distance > MAX_HAMMING_DISTANCE:
            continue
        hamming_passes += 1
        accepted, similarity, distance, ratio = verify_near_duplicate(
            left["shingles"],
            right["shingles"],
            left["token_count"],
            right["token_count"],
        )
        if not accepted:
            continue
        jaccard_passes += 1
        split_pair = "+".join(sorted((left["split"], right["split"])))
        split_pair_counts[split_pair] += 1
        if len(verified) < 250:
            verified.append(
                {
                    "splits": [left["split"], right["split"]],
                    "repositories": [left["repository"], right["repository"]],
                    "commit_hashes": [left["commit_hash"], right["commit_hash"]],
                    "languages": [left["language"], right["language"]],
                    "file_extensions": [
                        left["file_extension"],
                        right["file_extension"],
                    ],
                    "token_counts": [left["token_count"], right["token_count"]],
                    "shingle_jaccard": round(similarity, 4),
                    "simhash_hamming_distance": distance,
                    "token_length_ratio": round(ratio, 4),
                }
            )

    return {
        "schema_version": 1,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_dir": str(root),
        "sampling": {
            "strategy": "first batch from first, middle and last row groups of each shard",
            "batch_size_per_selected_row_group": sample_per_row_group,
            "sampled_shards_by_split": dict(shard_counts),
            "sampled_examples_by_split": dict(split_counts),
            "total_sampled_examples": len(sampled),
        },
        "method": {
            "normalization": "exact processed token IDs; no decoded source text",
            "shingle_size_tokens": SHINGLE_SIZE,
            "simhash_bits": SIMHASH_BITS,
            "bands": SIMHASH_BANDS,
            "bits_per_band": SIMHASH_BITS_PER_BAND,
            "max_hamming_distance": MAX_HAMMING_DISTANCE,
            "minimum_shingle_jaccard": MIN_SHINGLE_JACCARD,
            "minimum_token_length_ratio": MIN_LENGTH_RATIO,
            "maximum_bucket_size": max_bucket_size,
        },
        "candidate_search": {
            "distinct_cross_split_candidate_pairs": len(candidates),
            "bucket_pair_comparisons": bucket_pairs_considered,
            "oversized_buckets_skipped": oversized_buckets,
            "pairs_within_simhash_threshold": hamming_passes,
            "simhash_hamming_distance_histogram": dict(
                sorted(distance_histogram.items(), key=lambda item: int(item[0]))
            ),
            "verified_near_duplicate_pairs": jaccard_passes,
        },
        "verified_near_duplicate_pairs_by_split": dict(split_pair_counts),
        "verified_pairs_sample": verified,
        "source_code_or_commit_messages_saved": False,
        "full_corpus_near_duplicate_clearance": False,
        "limitations": [
            "This is a stratified sample; it is not a full-corpus near-duplicate proof.",
            "Oversized LSH buckets are skipped to avoid generic-content explosions.",
            "SimHash/LSH can miss near duplicates; candidate matches require manual review.",
            "Repository-family and legal/provenance gates are separate.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sample-per-row-group", type=int, default=32)
    parser.add_argument("--max-bucket-size", type=int, default=150)
    args = parser.parse_args()
    report = audit_near_duplicates(
        args.dataset_dir,
        sample_per_row_group=args.sample_per_row_group,
        max_bucket_size=args.max_bucket_size,
    )
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "sampled": report["sampling"]["sampled_examples_by_split"],
                "candidate_pairs": report["candidate_search"][
                    "distinct_cross_split_candidate_pairs"
                ],
                "verified_near_duplicates": report["candidate_search"][
                    "verified_near_duplicate_pairs"
                ],
                "output": str(output),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
