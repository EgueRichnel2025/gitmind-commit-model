"""Stratified, privacy-conscious sample audit of raw CommitChronicle diffs."""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gitmind_commit_model.data.chunking import chunk_commit_record
from gitmind_commit_model.data.filtering import filter_commit_record
from gitmind_commit_model.data.real_commit_experiment import (
    FastTokenizerAdapter,
    find_personal_data_file_sections,
    find_personal_data_patterns,
    find_secret_patterns,
)
from gitmind_commit_model.data.records import build_commit_record

DATASET_ID = "JetBrains-Research/commit-chronicle"
DATASET_REVISION = "5fd076e67b812a9f3d1999e5e40f71715f84bb51"
MODEL_ID = "Salesforce/codet5-small"
MODEL_REVISION = "b1ee9570c289f21b5922b9c768a1ce12957bf968"


def _safe_reference(
    split: str,
    shard: str,
    row_group: int,
    row_index: int,
    row: dict[str, Any],
) -> dict[str, Any]:
    mods = row.get("mods") or []
    first_path = ""
    first_change_type = ""
    if mods:
        first = mods[0]
        first_path = str(first.get("new_path") or first.get("old_path") or "")
        first_change_type = str(first.get("change_type") or "")
    suffix = Path(first_path).suffix.casefold() if first_path else ""
    return {
        "split": split,
        "shard": Path(shard).name,
        "row_group": row_group,
        "row_index_in_group": row_index,
        "language": str(row.get("language") or "unknown"),
        "license": str(row.get("license") or "unknown"),
        "file_extension": suffix or "[no extension]",
        "change_type": first_change_type or "unknown",
        "message_characters": len(str(row.get("message") or "")),
        "file_count": len(mods),
        "diff_characters": sum(len(str(mod.get("diff") or "")) for mod in mods),
    }


def audit_sample(
    *,
    metadata_dir: Path,
    cache_dir: Path,
    sample_per_row_group: int = 32,
    seed: int = 42,
) -> dict[str, Any]:
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download
    from transformers import AutoTokenizer

    if sample_per_row_group < 1:
        raise ValueError("sample_per_row_group must be positive.")

    tokenizer = FastTokenizerAdapter(
        AutoTokenizer.from_pretrained(
            MODEL_ID,
            revision=MODEL_REVISION,
            use_fast=True,
            local_files_only=True,
        )
    )
    rng = random.Random(seed)
    split_statistics: dict[str, dict[str, Any]] = {}
    language_counts: dict[str, Counter[str]] = defaultdict(Counter)
    license_counts: dict[str, Counter[str]] = defaultdict(Counter)
    category_counts: dict[str, Counter[str]] = defaultdict(Counter)
    rejection_counts: dict[str, Counter[str]] = defaultdict(Counter)
    manual_review_samples: dict[str, list[dict[str, Any]]] = defaultdict(list)
    total_chunks_by_split: Counter[str] = Counter()
    max_chunk_tokens_by_split: Counter[str] = Counter()
    target_lengths: dict[str, list[int]] = defaultdict(list)

    for split in ("train", "validation", "test"):
        metadata_path = metadata_dir / f"source_{split}_shard_metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        stats: Counter[str] = Counter()
        missing_shards: list[str] = []
        for item in metadata:
            try:
                local_path = hf_hub_download(
                    repo_id=DATASET_ID,
                    filename=item["path"],
                    repo_type="dataset",
                    revision=DATASET_REVISION,
                    cache_dir=str(cache_dir),
                    local_files_only=True,
                )
            except Exception:
                missing_shards.append(str(item["path"]))
                continue

            parquet = pq.ParquetFile(local_path)
            if parquet.metadata.num_rows != int(
                item["rows"]
            ) or parquet.metadata.num_row_groups != int(item["row_groups"]):
                raise RuntimeError(f"Parquet metadata mismatch: {item['path']}")

            row_groups = parquet.metadata.num_row_groups
            selected_groups = sorted({0, row_groups // 2, max(0, row_groups - 1)})
            for group_index in selected_groups:
                group_rows = parquet.read_row_group(group_index).to_pylist()
                if len(group_rows) > sample_per_row_group:
                    selected_indices = sorted(
                        rng.sample(range(len(group_rows)), sample_per_row_group)
                    )
                else:
                    selected_indices = list(range(len(group_rows)))
                for row_index in selected_indices:
                    row = group_rows[row_index]
                    stats["sampled_rows"] += 1
                    language = str(row.get("language") or "unknown")
                    license_name = str(row.get("license") or "unknown")
                    language_counts[split][language] += 1
                    license_counts[split][license_name] += 1

                    reference = _safe_reference(
                        split,
                        str(item["path"]),
                        group_index,
                        row_index,
                        row,
                    )
                    record = build_commit_record(row)
                    if record is None:
                        stats["invalid_or_unapproved_license"] += 1
                        rejection_counts[split]["invalid_or_unapproved_license"] += 1
                        continue

                    secrets = find_secret_patterns(record)
                    if secrets:
                        stats["secret_commits_rejected"] += 1
                        for category in secrets:
                            category_counts[split][f"secret:{category}"] += 1
                            if len(manual_review_samples[f"secret:{category}"]) < 20:
                                manual_review_samples[f"secret:{category}"].append(reference)
                        rejection_counts[split]["potential_sensitive_content"] += 1
                        continue

                    target_personal = find_personal_data_patterns(record.target_message)
                    if target_personal:
                        stats["target_personal_data_rejected"] += 1
                        for category in target_personal:
                            category_counts[split][f"target_personal:{category}"] += 1
                            if len(manual_review_samples[f"target_personal:{category}"]) < 20:
                                manual_review_samples[f"target_personal:{category}"].append(
                                    reference
                                )
                        rejection_counts[split]["personal_data_in_target"] += 1
                        continue

                    personal_sections = find_personal_data_file_sections(record)
                    for categories in personal_sections.values():
                        for category in categories:
                            category_counts[split][f"file_personal:{category}"] += 1
                            if len(manual_review_samples[f"file_personal:{category}"]) < 20:
                                manual_review_samples[f"file_personal:{category}"].append(reference)

                    filtering = filter_commit_record(
                        record,
                        additional_exclusion_reasons=personal_sections,
                    )
                    for category, count in filtering.removed_by_reason.items():
                        category_counts[split][f"filtered_file_section:{category}"] += count
                    if filtering.record is None:
                        stats["all_file_sections_filtered"] += 1
                        rejection_counts[split][
                            filtering.rejection_reason or "all_files_filtered"
                        ] += 1
                        continue

                    target_length = len(
                        tokenizer.encode(
                            filtering.record.target_message,
                            add_special_tokens=True,
                        )
                    )
                    target_lengths[language].append(target_length)
                    stats["target_messages_checked"] += 1
                    if target_length > 128:
                        stats["target_over_128_tokens"] += 1

                    chunks = chunk_commit_record(
                        filtering.record,
                        tokenizer,
                        max_source_tokens=512,
                        overlap_tokens=32,
                    )
                    if not chunks:
                        stats["chunking_failures"] += 1
                        continue
                    chunk_lengths = [chunk.input_token_count for chunk in chunks]
                    if max(chunk_lengths) > 512:
                        stats["source_budget_violations"] += 1
                    total_chunks_by_split[split] += len(chunks)
                    max_chunk_tokens_by_split[split] = max(
                        max_chunk_tokens_by_split[split],
                        max(chunk_lengths),
                    )
                    stats["retained_commits_sample"] += 1
                    stats["chunks_generated_sample"] += len(chunks)

        stats["expected_shards"] = len(metadata)
        stats["cached_shards"] = len(metadata) - len(missing_shards)
        stats["missing_shards"] = len(missing_shards)
        stats["missing_shard_names_sample"] = missing_shards[:20]
        split_statistics[split] = dict(stats)

    all_languages = sorted({language for split in language_counts.values() for language in split})
    report = {
        "schema_version": 1,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset": DATASET_ID,
        "dataset_revision": DATASET_REVISION,
        "model": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "sample_seed": seed,
        "sample_per_row_group": sample_per_row_group,
        "sample_design": (
            "first, middle and last row group of every cached source shard; "
            "deterministic random rows per selected group"
        ),
        "split_statistics": split_statistics,
        "languages_seen": all_languages,
        "language_counts": {
            split: dict(sorted(counts.items())) for split, counts in language_counts.items()
        },
        "license_counts": {
            split: dict(sorted(counts.items())) for split, counts in license_counts.items()
        },
        "filtering_categories": {
            split: dict(sorted(counts.items())) for split, counts in category_counts.items()
        },
        "rejections": {
            split: dict(sorted(counts.items())) for split, counts in rejection_counts.items()
        },
        "chunk_statistics": {
            split: {
                "sampled_chunks": total_chunks_by_split[split],
                "maximum_chunk_tokens": max_chunk_tokens_by_split[split],
            }
            for split in ("train", "validation", "test")
        },
        "target_token_lengths": {
            language: {
                "count": len(values),
                "mean": round(sum(values) / len(values), 2),
                "max": max(values),
                "over_128": sum(value > 128 for value in values),
            }
            for language, values in sorted(target_lengths.items())
            if values
        },
        "manual_review_references": dict(manual_review_samples),
        "raw_diff_or_secret_values_saved": False,
        "full_corpus_coverage": all(
            split_statistics[split]["missing_shards"] == 0
            for split in ("train", "validation", "test")
        ),
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--metadata-dir", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sample-per-row-group", type=int, default=32)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = audit_sample(
        metadata_dir=args.metadata_dir,
        cache_dir=args.cache_dir,
        sample_per_row_group=args.sample_per_row_group,
        seed=args.seed,
    )
    destination = args.output.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "sampled_rows": {
                    split: values.get("sampled_rows", 0)
                    for split, values in report["split_statistics"].items()
                },
                "languages_seen": report["languages_seen"],
                "full_corpus_coverage": report["full_corpus_coverage"],
                "output": str(destination),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
