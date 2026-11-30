#!/usr/bin/env python3
"""Build a stratified qualitative review of an existing pilot evaluation report.

Reads only the validation split. The displayed source is decoded from the exact
input_ids stored for the model, so it represents the chunked/token-limited input,
not necessarily the complete original Git diff.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from transformers import AutoTokenizer


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evenly_spaced(items: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    if count <= 0 or not items:
        return []
    if len(items) <= count:
        return list(items)
    if count == 1:
        return [items[len(items) // 2]]
    positions = [round(i * (len(items) - 1) / (count - 1)) for i in range(count)]
    return [items[position] for position in positions]


def select_stratified_examples(
    report: dict[str, Any], *, per_group: int = 5
) -> list[tuple[str, int]]:
    examples = report["examples"]
    baseline = report["baseline"]["per_example"]
    candidate = report["candidate"]["per_example"]
    if not (len(examples) == len(baseline) == len(candidate)):
        raise ValueError("Report examples and per-example metrics have different lengths.")

    rows: list[dict[str, Any]] = []
    for position, (example, base, cand) in enumerate(
        zip(examples, baseline, candidate, strict=True)
    ):
        rows.append(
            {
                "position": position,
                "delta": float(cand["token_f1"]) - float(base["token_f1"]),
                "baseline_f1": float(base["token_f1"]),
                "candidate_f1": float(cand["token_f1"]),
                "validation_index": int(example["validation_index"]),
            }
        )

    positive = sorted(
        (row for row in rows if row["delta"] > 1e-12),
        key=lambda row: row["delta"],
        reverse=True,
    )
    top_positive = positive[:per_group]
    top_positions = {row["position"] for row in top_positive}
    remaining_positive = [row for row in positive if row["position"] not in top_positions]
    mid_positive = evenly_spaced(remaining_positive, per_group)

    ties = [row for row in rows if abs(row["delta"]) <= 1e-12]
    ties.sort(
        key=lambda row: (
            row["baseline_f1"] + row["candidate_f1"],
            row["candidate_f1"],
            row["validation_index"],
        ),
        reverse=True,
    )
    no_change = ties[:per_group]

    regressions = sorted(
        (row for row in rows if row["delta"] < -1e-12),
        key=lambda row: row["delta"],
    )[:per_group]

    selected: list[tuple[str, int]] = []
    for group, group_rows in (
        ("top_improvement", top_positive),
        ("other_improvement", mid_positive),
        ("no_token_f1_change", no_change),
        ("regression", regressions),
    ):
        selected.extend((group, row["position"]) for row in group_rows)

    if len(selected) != per_group * 4:
        raise ValueError(
            "Not enough examples in one or more strata to create the requested review: "
            f"selected {len(selected)} of {per_group * 4}. "
            f"positive={len(positive)}, ties={len(ties)}, regressions="
            f"{sum(row['delta'] < -1e-12 for row in rows)}"
        )
    return selected


def index_validation_rows(
    validation_dir: Path, expected_shards: list[dict[str, Any]]
) -> tuple[list[tuple[Path, int, int]], list[int]]:
    files = sorted(validation_dir.glob("*.parquet"))
    expected_names = {item["filename"] for item in expected_shards}
    actual_names = {path.name for path in files}
    if expected_names != actual_names:
        raise ValueError(
            "Validation shard inventory mismatch: "
            f"missing={sorted(expected_names - actual_names)[:5]}, "
            f"extra={sorted(actual_names - expected_names)[:5]}"
        )

    descriptors: list[tuple[Path, int, int]] = []
    starts: list[int] = []
    offset = 0
    for path in files:
        parquet = pq.ParquetFile(path)
        required = {
            "input_ids", "labels", "repository", "commit_hash", "file_path",
            "change_type", "language", "license", "chunk_index", "chunk_count",
            "source_length",
        }
        missing = required - set(parquet.schema_arrow.names)
        if missing:
            raise ValueError(f"{path.name} is missing required columns: {sorted(missing)}")
        for row_group in range(parquet.num_row_groups):
            rows = parquet.metadata.row_group(row_group).num_rows
            starts.append(offset)
            descriptors.append((path, row_group, rows))
            offset += rows
    return descriptors, starts


def read_selected_rows(
    indices: list[int], descriptors: list[tuple[Path, int, int]], starts: list[int]
) -> dict[int, dict[str, Any]]:
    total_rows = sum(item[2] for item in descriptors)
    cache: dict[tuple[Path, int], list[dict[str, Any]]] = {}
    output: dict[int, dict[str, Any]] = {}
    for index in sorted(set(indices)):
        if index < 0 or index >= total_rows:
            raise IndexError(f"Validation index {index} outside 0..{total_rows - 1}")
        slot = bisect.bisect_right(starts, index) - 1
        path, group, _ = descriptors[slot]
        key = (path, group)
        if key not in cache:
            cache[key] = pq.ParquetFile(path).read_row_group(group).to_pylist()
        output[index] = cache[key][index - starts[slot]]
    return output


def build_review(
    *,
    report_path: Path,
    sample_path: Path,
    dataset_dir: Path,
    tokenizer_path: Path,
    per_group: int,
) -> dict[str, Any]:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    sample = json.loads(sample_path.read_text(encoding="utf-8"))

    if report.get("split") != "validation" or sample.get("split") != "validation":
        raise ValueError("Only validation reports and validation samples are accepted.")
    if sample.get("schema_version") != 1:
        raise ValueError("Unsupported frozen-sample schema.")
    sample_digest = sha256_file(sample_path)
    if report.get("sample_sha256") != sample_digest:
        raise ValueError("The evaluation report does not reference this exact frozen sample.")
    frozen_indices = set(sample.get("indices", []))
    report_indices = report.get("selection", {}).get("selected_validation_indices", [])
    example_indices = [int(item["validation_index"]) for item in report.get("examples", [])]
    if report_indices != example_indices:
        raise ValueError("Report example order does not match its recorded validation indices.")
    if any(index not in frozen_indices for index in report_indices):
        raise ValueError("The evaluation report contains indices outside the frozen sample.")
    if report.get("sample_limit_applied") != 50:
        raise ValueError(
            "Expected the 50-example pilot report; refusing an unexpected evaluation size."
        )

    manifest_path = dataset_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    validation_info = manifest.get("splits", {}).get("validation", {})
    if validation_info.get("completed") is not True:
        raise ValueError("Dataset manifest does not mark validation as complete.")

    descriptors, starts = index_validation_rows(
        dataset_dir / "validation", validation_info.get("shards", [])
    )
    rows_by_index = read_selected_rows(
        [int(item["validation_index"]) for item in report["examples"]],
        descriptors,
        starts,
    )
    tokenizer = AutoTokenizer.from_pretrained(
        tokenizer_path, local_files_only=True, use_fast=True
    )
    chosen = select_stratified_examples(report, per_group=per_group)
    reviewed: list[dict[str, Any]] = []

    for group, position in chosen:
        result = report["examples"][position]
        index = int(result["validation_index"])
        row = rows_by_index[index]
        decoded_input = tokenizer.decode(row["input_ids"], skip_special_tokens=True)
        decoded_reference = tokenizer.decode(row["labels"], skip_special_tokens=True).strip()
        report_reference = str(result["reference"]).strip()
        base_score = report["baseline"]["per_example"][position]
        candidate_score = report["candidate"]["per_example"][position]
        reviewed.append(
            {
                "stratum": group,
                "validation_index": index,
                "example_id": row.get("example_id"),
                "commit_id": row.get("commit_id"),
                "commit_hash": row.get("commit_hash"),
                "repository": row.get("repository"),
                "language": row.get("language"),
                "license": row.get("license"),
                "file_path": row.get("file_path"),
                "change_type": row.get("change_type"),
                "file_section_index": row.get("file_section_index"),
                "chunk_index": row.get("chunk_index"),
                "chunk_count": row.get("chunk_count"),
                "source_length_tokens": row.get("source_length"),
                "target_length_tokens": row.get("target_length"),
                "model_input": decoded_input,
                "reference": report_reference,
                "decoded_reference_from_parquet": decoded_reference,
                "reference_matches_parquet": report_reference == decoded_reference,
                "baseline_prediction": result["baseline_prediction"],
                "candidate_prediction": result["candidate_prediction"],
                "baseline_scores": base_score,
                "candidate_scores": candidate_score,
                "token_f1_delta": float(candidate_score["token_f1"])
                - float(base_score["token_f1"]),
                "rouge_l_delta": float(candidate_score["rouge_l_f1"])
                - float(base_score["rouge_l_f1"]),
            }
        )

    return {
        "schema_version": 1,
        "source_report": str(report_path),
        "source_report_sha256": sha256_file(report_path),
        "frozen_sample": str(sample_path),
        "frozen_sample_sha256": sample_digest,
        "split": "validation",
        "evaluated_examples": report["sample_size"],
        "reviewed_examples": len(reviewed),
        "selection": {
            "method": "stratified_by_candidate_minus_baseline_token_f1",
            "per_group": per_group,
            "groups": [
                "top_improvement", "other_improvement",
                "no_token_f1_change", "regression",
            ],
        },
        "source_representation": (
            "Decoded input_ids stored in validation Parquet: exact chunked/token-limited "
            "model input. It is not claimed to be the complete original Git diff."
        ),
        "dataset_manifest_sha256": sha256_file(manifest_path),
        "examples": reviewed,
    }


def render_markdown(review: dict[str, Any]) -> str:
    sections = {
        "top_improvement": "Forte amélioration du Token F1",
        "other_improvement": "Autres améliorations",
        "no_token_f1_change": "Aucun changement du Token F1",
        "regression": "Régressions",
    }
    lines = [
        "# Analyse qualitative — pilote GitMind 500 étapes",
        "",
        "## Périmètre et méthode",
        "",
        f"- Rapport évalué : {review['source_report']}",
        f"- Échantillon évalué : {review['evaluated_examples']} exemples du split validation.",
        f"- Exemples examinés : {review['reviewed_examples']}.",
        "- Sélection : 5 exemples par strate, selon le delta de Token F1 candidat − baseline.",
        "- Les données du split test ne sont pas ouvertes par ce script.",
        "- L'entrée affichée est reconstruite en décodant input_ids du Parquet. "
        "Elle correspond à l'entrée chunkée/tronquée réellement fournie au modèle, "
        "pas nécessairement au diff Git complet.",
        "",
        "Les exemples sont des cas d'analyse, pas une évaluation humaine en aveugle. "
        "Les commentaires sur leur pertinence doivent être ajoutés après lecture.",
        "",
    ]
    for group, title in sections.items():
        lines.extend([f"## {title}", ""])
        group_rows = [item for item in review["examples"] if item["stratum"] == group]
        for item in group_rows:
            lines.extend(
                [
                    f"### Validation #{item['validation_index']} — "
                    f"{item['repository']} — {item['file_path']}",
                    "",
                    f"- Langage : {item['language']} | Changement : {item['change_type']} "
                    f"| Licence : {item['license']}",
                    f"- Commit : {item['commit_hash']}",
                    f"- Chunk : {item['chunk_index'] + 1}/{item['chunk_count']} "
                    f"| Source : {item['source_length_tokens']} tokens "
                    f"| Cible : {item['target_length_tokens']} tokens",
                    f"- Token F1 : baseline {item['baseline_scores']['token_f1']:.4f} "
                    f"→ candidat {item['candidate_scores']['token_f1']:.4f} "
                    f"(Δ {item['token_f1_delta']:+.4f})",
                    f"- ROUGE-L : baseline {item['baseline_scores']['rouge_l_f1']:.4f} "
                    f"→ candidat {item['candidate_scores']['rouge_l_f1']:.4f} "
                    f"(Δ {item['rouge_l_delta']:+.4f})",
                    f"- Référence Parquet identique au rapport : "
                    f"{item['reference_matches_parquet']}",
                    "",
                    "**Entrée réellement fournie au modèle**",
                    "",
                    "~~~~text",
                    item["model_input"],
                    "~~~~",
                    "",
                    "**Message attendu**",
                    "",
                    "~~~~text",
                    item["reference"],
                    "~~~~",
                    "",
                    "**CodeT5 original**",
                    "",
                    "~~~~text",
                    item["baseline_prediction"],
                    "~~~~",
                    "",
                    "**GitMind pilote**",
                    "",
                    "~~~~text",
                    item["candidate_prediction"],
                    "~~~~",
                    "",
                    "---",
                    "",
                ]
            )
    lines.extend(
        [
            "## Limites",
            "",
            "- 50 exemples constituent un pilote exploratoire, pas une évaluation finale.",
            "- Les métriques lexicales ne remplacent pas un jugement humain de pertinence.",
            "- L'entrée décodée est limitée au chunk enregistré dans le Parquet.",
            "- Le pilote ne permet pas d'affirmer que le modèle comprend sémantiquement le code.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--sample-file", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, required=True)
    parser.add_argument("--per-group", type=int, default=5)
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("artifacts/evaluation/pilot500_qualitative_20.json"),
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=Path("docs/ANALYSE_QUALITATIVE_PILOT_500.md"),
    )
    args = parser.parse_args()
    if args.per_group < 1:
        parser.error("--per-group must be positive")

    review = build_review(
        report_path=args.report,
        sample_path=args.sample_file,
        dataset_dir=args.dataset_dir,
        tokenizer_path=args.tokenizer,
        per_group=args.per_group,
    )
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(review, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(render_markdown(review), encoding="utf-8")
    print("QUALITATIVE PILOT REVIEW: SUCCESS")
    print(f"Split: {review['split']}")
    print(f"Evaluated examples: {review['evaluated_examples']}")
    print(f"Reviewed examples: {review['reviewed_examples']}")
    print(f"Output JSON: {args.output_json}")
    print(f"Output Markdown: {args.output_md}")
    print("Test split opened: no")
    for group in review["selection"]["groups"]:
        count = sum(item["stratum"] == group for item in review["examples"])
        print(f"{group}: {count}")
    mismatches = sum(
        not item["reference_matches_parquet"] for item in review["examples"]
    )
    print(f"Reference/Parquet mismatches: {mismatches}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
