#!/usr/bin/env python3
"""Evaluate commit-message generation on a frozen validation-only sample."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import torch
from torch.utils.data import DataLoader
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

from gitmind_commit_model.evaluation.metrics import (
    aggregate_scores,
    paired_bootstrap_intervals,
    score_pair,
)
from gitmind_commit_model.evaluation_sample import (
    create_validation_sample,
    load_and_verify_validation_sample,
    select_evaluation_indices,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _collate(rows: list[dict[str, Any]], pad_token_id: int) -> dict[str, torch.Tensor]:
    input_width = max(len(row["input_ids"]) for row in rows)
    label_width = max(len(row["labels"]) for row in rows)
    input_ids = torch.full((len(rows), input_width), pad_token_id, dtype=torch.long)
    attention_mask = torch.zeros_like(input_ids)
    labels = torch.full((len(rows), label_width), -100, dtype=torch.long)
    for index, row in enumerate(rows):
        source = torch.as_tensor(row["input_ids"], dtype=torch.long)
        target = torch.as_tensor(row["labels"], dtype=torch.long)
        input_ids[index, : len(source)] = source
        attention_mask[index, : len(source)] = 1
        labels[index, : len(target)] = target
    return {"input_ids": input_ids, "attention_mask": attention_mask, "labels": labels}


def evaluate_one_model(
    *,
    model_ref: str,
    revision: str | None,
    dataset,
    indices: list[int],
    batch_size: int,
    num_beams: int,
    max_new_tokens: int,
    device: torch.device,
    cache_dir: Path | None,
    tokenizer,
) -> tuple[dict[str, Any], list[str], list[str], list[dict[str, float]]]:
    model = AutoModelForSeq2SeqLM.from_pretrained(model_ref, revision=revision, cache_dir=cache_dir)
    model.to(device)
    model.eval()
    pad_token_id = tokenizer.pad_token_id
    if pad_token_id is None:
        raise ValueError("Tokenizer has no pad_token_id; refusing ambiguous padding.")

    loader = DataLoader(
        torch.utils.data.Subset(dataset, indices),
        batch_size=batch_size,
        shuffle=False,
        collate_fn=lambda rows: _collate(rows, pad_token_id),
        num_workers=0,
    )
    predictions: list[str] = []
    references: list[str] = []
    loss_numerator = 0.0
    loss_tokens = 0
    with torch.inference_mode():
        for batch in loader:
            batch = {key: value.to(device) for key, value in batch.items()}
            outputs = model(**batch)
            token_count = int(batch["labels"].ne(-100).sum().item())
            loss_numerator += float(outputs.loss.item()) * token_count
            loss_tokens += token_count
            generated = model.generate(
                input_ids=batch["input_ids"],
                attention_mask=batch["attention_mask"],
                num_beams=num_beams,
                num_return_sequences=1,
                max_new_tokens=max_new_tokens,
                do_sample=False,
            )
            predictions.extend(tokenizer.batch_decode(generated, skip_special_tokens=True))
            label_ids = batch["labels"].clone()
            label_ids[label_ids == -100] = pad_token_id
            references.extend(tokenizer.batch_decode(label_ids, skip_special_tokens=True))
    model_scores = aggregate_scores(predictions, references)
    model_scores["validation_loss"] = loss_numerator / loss_tokens if loss_tokens else None
    model_scores["model_ref"] = model_ref
    model_scores["revision"] = revision
    model_scores["device"] = str(device)
    per_example = [score_pair(pred, ref) for pred, ref in zip(predictions, references, strict=True)]
    del model
    if device.type == "cuda":
        torch.cuda.empty_cache()
    return model_scores, predictions, references, per_example


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        required=True,
        help="Dataset root containing manifest.json and validation/.",
    )
    parser.add_argument(
        "--create-sample",
        action="store_true",
        help="Create a deterministic validation sample; does not load a model.",
    )
    parser.add_argument(
        "--verify-sample",
        action="store_true",
        help="Verify a frozen validation sample; no model is loaded.",
    )
    parser.add_argument("--sample-size", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261130)
    parser.add_argument(
        "--sample-file",
        type=Path,
        default=Path("artifacts/evaluation/validation_indices_seed_20261130.json"),
    )
    parser.add_argument("--model", help="Candidate checkpoint directory or model ID.")
    parser.add_argument("--revision", help="Optional immutable model revision.")
    parser.add_argument("--baseline-model", default="Salesforce/codet5-small")
    parser.add_argument("--baseline-revision", default="b1ee9570c289f21b5922b9c768a1ce12957bf968")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--num-beams", type=int, default=5)
    parser.add_argument("--max-new-tokens", type=int, default=128)
    parser.add_argument(
        "--max-examples",
        type=int,
        help="Optional smoke limit; must be explicitly reported and is not final evaluation.",
    )
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/evaluation/evaluation_results.json")
    )
    parser.add_argument("--bootstrap-samples", type=int, default=10000)
    args = parser.parse_args()

    if args.create_sample and args.verify_sample:
        parser.error("--create-sample and --verify-sample cannot be used together")

    if args.create_sample:
        sample = create_validation_sample(
            args.dataset_dir, sample_size=args.sample_size, seed=args.seed
        )
        args.sample_file.parent.mkdir(parents=True, exist_ok=True)
        args.sample_file.write_text(json.dumps(sample, indent=2) + "\n", encoding="utf-8")
        print(f"Validation sample saved: {args.sample_file} ({len(sample['indices'])} indices)")
        print("No model loaded; no test split accessed.")
        return 0

    if args.verify_sample:
        dataset, sample = load_and_verify_validation_sample(args.dataset_dir, args.sample_file)
        indices = sample["indices"]
        print("VALIDATION SAMPLE: VERIFIED")
        print(f"Examples: {len(indices)} / {len(dataset)}")
        print(f"Seed: {sample['seed']}")
        print(f"Index range: {indices[0]}..{indices[-1]}")
        print(f"Manifest SHA-256: {sample['manifest_sha256']}")
        print(f"Validation shards: {len(sample['validation_shards'])}")
        print("Indices: sorted, unique and in range")
        print("No model loaded; test split not opened.")
        return 0

    if not args.model:
        parser.error("--model is required unless --create-sample or --verify-sample is used")
    if args.batch_size < 1 or args.num_beams < 1 or args.max_new_tokens < 1:
        parser.error("batch size, beams and max new tokens must be positive")
    dataset, sample = load_and_verify_validation_sample(args.dataset_dir, args.sample_file)
    try:
        indices = select_evaluation_indices(
            sample["indices"], max_examples=args.max_examples, seed=args.seed
        )
    except ValueError as exc:
        parser.error(str(exc))

    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA requested but unavailable.")
    device = torch.device(
        "cuda"
        if args.device == "cuda" or (args.device == "auto" and torch.cuda.is_available())
        else "cpu"
    )
    print(
        f"Evaluating {len(indices)} fixed validation examples on {device}; "
        "test split is not opened."
    )
    tokenizer = AutoTokenizer.from_pretrained(
        args.baseline_model,
        revision=args.baseline_revision,
        cache_dir=args.cache_dir,
        use_fast=True,
    )
    baseline, base_predictions, references, base_per_example = evaluate_one_model(
        model_ref=args.baseline_model,
        revision=args.baseline_revision,
        dataset=dataset,
        indices=indices,
        batch_size=args.batch_size,
        num_beams=args.num_beams,
        max_new_tokens=args.max_new_tokens,
        device=device,
        cache_dir=args.cache_dir,
        tokenizer=tokenizer,
    )
    candidate, candidate_predictions, candidate_references, candidate_per_example = (
        evaluate_one_model(
            model_ref=args.model,
            revision=args.revision,
            dataset=dataset,
            indices=indices,
            batch_size=args.batch_size,
            num_beams=args.num_beams,
            max_new_tokens=args.max_new_tokens,
            device=device,
            cache_dir=args.cache_dir,
            tokenizer=tokenizer,
        )
    )
    if references != candidate_references:
        raise RuntimeError(
            "Baseline and candidate decoded references differ; paired comparison aborted."
        )
    paired = paired_bootstrap_intervals(
        candidate_per_example,
        base_per_example,
        samples=args.bootstrap_samples,
        seed=args.seed,
    )
    result = {
        "schema_version": 1,
        "created_utc": datetime.now(UTC).isoformat(),
        "protocol": "docs/PROTOCOLE_EVALUATION.md",
        "split": "validation",
        "sample_file": str(args.sample_file),
        "sample_sha256": _sha256(args.sample_file),
        "sample_size": len(indices),
        "sample_limit_applied": args.max_examples,
        "selection": {
            "strategy": "full_frozen_sample"
            if args.max_examples is None
            else "seeded_random_subset_of_frozen_sample",
            "seed": args.seed,
            "selected_validation_indices": indices,
        },
        "generation": {
            "num_beams": args.num_beams,
            "num_return_sequences": 1,
            "max_new_tokens": args.max_new_tokens,
            "do_sample": False,
        },
        "runtime": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "device": str(device),
            "transformers": __import__("transformers").__version__,
        },
        "baseline": baseline,
        "candidate": candidate,
        "paired_bootstrap_candidate_minus_baseline": paired,
        "examples": [
            {
                "validation_index": index,
                "reference": reference,
                "baseline_prediction": base,
                "candidate_prediction": candidate_pred,
            }
            for index, reference, base, candidate_pred in zip(
                indices, references, base_predictions, candidate_predictions, strict=True
            )
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Results written: {args.output}")
    print(
        json.dumps(
            {
                "baseline": baseline,
                "candidate": candidate,
                "paired_bootstrap_candidate_minus_baseline": paired,
            },
            indent=2,
        )
    )
    if args.max_examples is not None:
        print("WARNING: smoke subset only; these scores are not final evaluation results.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
