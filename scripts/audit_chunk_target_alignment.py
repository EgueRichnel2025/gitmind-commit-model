"""Measure lexical anchoring of global commit messages in individual chunks.

This is a diagnostic proxy, not a semantic correctness score. It samples only
train and validation processed Parquet shards and writes aggregate statistics;
no code, commit messages, or test-split rows are saved.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

STOPWORDS = set(
    "the a an and or to of for in on at by with from into as is are be this "
    "that it its new update fix add remove change use".split()
)
SPLITS = ("train", "validation")


def terms(text: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_+-]{1,}", text.lower())
        if token not in STOPWORDS
    ]


def quantile(values: list[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return round(ordered[lower] * (1 - fraction) + ordered[upper] * fraction, 4)


def summarize(values: list[float]) -> dict[str, Any]:
    return {
        "count": len(values),
        "mean": round(statistics.fmean(values), 4) if values else None,
        "median": quantile(values, 0.5),
        "p10": quantile(values, 0.1),
        "below_25_percent": sum(value < 0.25 for value in values),
        "below_50_percent": sum(value < 0.5 for value in values),
    }


def audit_split(dataset_dir: Path, split: str, sample_per_row_group: int, tokenizer: Any) -> dict[str, Any]:
    import pyarrow.parquet as pq

    values: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: {"target_term_coverage": [], "source_term_precision": []}
    )
    row_groups_sampled = 0
    shards = sorted((dataset_dir / split).glob("*.parquet"))
    if not shards:
        raise FileNotFoundError(f"No Parquet shards found for {split}.")

    for shard in shards:
        parquet = pq.ParquetFile(shard)
        group_count = parquet.metadata.num_row_groups
        for group_index in sorted({0, group_count // 2, group_count - 1}):
            batch = next(
                parquet.iter_batches(
                    batch_size=sample_per_row_group,
                    row_groups=[group_index],
                    columns=["input_ids", "labels", "chunk_count"],
                ),
                None,
            )
            if batch is None:
                continue
            row_groups_sampled += 1
            for row in batch.to_pylist():
                source = tokenizer.decode(row["input_ids"], skip_special_tokens=True)
                target_ids = [token for token in row["labels"] if token != -100]
                target = tokenizer.decode(target_ids, skip_special_tokens=True)
                source_terms = set(terms(source))
                target_terms = set(terms(target))
                coverage = (
                    len(source_terms & target_terms) / len(target_terms)
                    if target_terms
                    else 0.0
                )
                precision = (
                    len(source_terms & target_terms) / len(source_terms)
                    if source_terms
                    else 0.0
                )
                group = "multi_chunk" if int(row.get("chunk_count") or 0) > 1 else "single_chunk"
                values[group]["target_term_coverage"].append(coverage)
                values[group]["source_term_precision"].append(precision)

    return {
        "shards": len(shards),
        "row_groups_sampled": row_groups_sampled,
        "sampled_examples": sum(len(items["target_term_coverage"]) for items in values.values()),
        "by_chunk_type": {
            group: {
                "target_term_coverage": summarize(items["target_term_coverage"]),
                "source_term_precision": summarize(items["source_term_precision"]),
            }
            for group, items in sorted(values.items())
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sample-per-row-group", type=int, default=32)
    parser.add_argument("--tokenizer-id", default="Salesforce/codet5-small")
    parser.add_argument(
        "--tokenizer-revision",
        default="b1ee9570c289f21b5922b9c768a1ce12957bf968",
    )
    parser.add_argument("--local-files-only", action="store_true")
    args = parser.parse_args()

    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        args.tokenizer_id,
        revision=args.tokenizer_revision,
        use_fast=True,
        local_files_only=args.local_files_only,
    )
    report = {
        "schema_version": 1,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_dir": str(args.dataset_dir.resolve()),
        "tokenizer_id": args.tokenizer_id,
        "tokenizer_revision": args.tokenizer_revision,
        "sample_per_row_group": args.sample_per_row_group,
        "sampling": "first batch from first, middle and last row groups of every shard",
        "metric_definition": (
            "Set overlap of non-stopword target terms and source terms. "
            "Coverage = shared target terms / unique target terms. "
            "Precision = shared target terms / unique source terms."
        ),
        "splits": {
            split: audit_split(
                args.dataset_dir, split, args.sample_per_row_group, tokenizer
            )
            for split in SPLITS
        },
        "limitations": [
            "Lexical overlap is only a proxy; synonyms and semantic entailment are not measured.",
            "Low overlap does not prove a wrong label; a chunk may describe behavior indirectly.",
            "Rows are sampled, not unique commits; multi-chunk commits can be overrepresented.",
            "The report stores aggregate counts only, not source code or commit messages.",
            "The test split is deliberately not read.",
        ],
        "source_code_or_commit_messages_saved": False,
        "test_split_read": False,
    }
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "splits": report["splits"]}, indent=2))


if __name__ == "__main__":
    main()
