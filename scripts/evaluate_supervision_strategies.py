"""Paired inference comparison: one historical window vs one complete commit input.

The script reads the prepared paired sample JSON only. It never reads dataset
shards, never accesses the test split, and never trains or modifies a checkpoint.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import torch
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

from gitmind_commit_model.evaluation.metrics import (
    aggregate_scores,
    paired_bootstrap_intervals,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_checkpoint(model_dir: Path) -> Path:
    """Resolve the latest complete Hugging Face checkpoint under a Drive folder."""
    weight_names = {"model.safetensors", "pytorch_model.bin"}
    candidates: list[tuple[int, Path]] = []
    for config in model_dir.rglob("config.json"):
        checkpoint_dir = config.parent
        if not any((checkpoint_dir / name).is_file() for name in weight_names):
            continue
        step = -1
        trainer_state = checkpoint_dir / "trainer_state.json"
        if trainer_state.is_file():
            try:
                step = int(
                    json.loads(trainer_state.read_text(encoding="utf-8")).get("global_step", -1)
                )
            except (OSError, ValueError, json.JSONDecodeError):
                pass
        suffix = checkpoint_dir.name.rsplit("checkpoint-", maxsplit=1)
        if len(suffix) == 2 and suffix[1].isdigit():
            step = max(step, int(suffix[1]))
        candidates.append((step, checkpoint_dir))
    if not candidates:
        raise FileNotFoundError(f"No complete Hugging Face checkpoint found under {model_dir}")
    candidates.sort(key=lambda item: (item[0], str(item[1])))
    selected = candidates[-1][1]
    print(f"Resolved checkpoint: {selected} (step={candidates[-1][0]})")
    return selected


def _historical_choice(commit_id: str, count: int, seed: int) -> int:
    """Choose one historical chunk per commit reproducibly and independently."""
    if count < 1:
        raise ValueError("Every paired commit must contain at least one historical input.")
    payload = f"{seed}\0{commit_id}".encode()
    value = int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")
    return value % count


class PairedInputDataset(Dataset):
    def __init__(self, records: list[dict[str, Any]], mode: str) -> None:
        if mode not in {"historical", "commit_level"}:
            raise ValueError(f"Unsupported mode: {mode}")
        self.rows: list[dict[str, Any]] = []
        for record in records:
            if mode == "historical":
                index = int(record["selected_historical_input_index"])
                source = record["historical_inputs"][index]["input_ids"]
            else:
                source = record["commit_input_ids"]
            if not source:
                raise ValueError(f"Empty source input for {record['commit_id']}")
            self.rows.append(
                {
                    "commit_id": record["commit_id"],
                    "input_ids": list(source),
                    "labels": list(record["target_ids"]),
                    "reference": record["reference"],
                }
            )

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> dict[str, Any]:
        return self.rows[index]


def _collate(rows: list[dict[str, Any]], pad_token_id: int) -> dict[str, torch.Tensor]:
    input_width = max(len(row["input_ids"]) for row in rows)
    label_width = max(len(row["labels"]) for row in rows)
    input_ids = torch.full((len(rows), input_width), pad_token_id, dtype=torch.long)
    attention_mask = torch.zeros_like(input_ids)
    labels = torch.full((len(rows), label_width), -100, dtype=torch.long)
    for index, row in enumerate(rows):
        source = torch.tensor(row["input_ids"], dtype=torch.long)
        target = torch.tensor(row["labels"], dtype=torch.long)
        input_ids[index, : len(source)] = source
        attention_mask[index, : len(source)] = 1
        labels[index, : len(target)] = target
    return {
        "input_ids": input_ids,
        "attention_mask": attention_mask,
        "labels": labels,
    }


def _evaluate_mode(
    *,
    model: Any,
    tokenizer: Any,
    records: list[dict[str, Any]],
    mode: str,
    batch_size: int,
    num_beams: int,
    max_new_tokens: int,
    device: torch.device,
) -> tuple[dict[str, Any], list[str], list[dict[str, float]], float]:
    dataset = PairedInputDataset(records, mode)
    loader = DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=False,
        num_workers=0,
        collate_fn=lambda rows: _collate(rows, tokenizer.pad_token_id),
    )
    predictions: list[str] = []
    references = [row["reference"] for row in dataset.rows]
    loss_numerator = 0.0
    loss_tokens = 0

    model.eval()
    with torch.inference_mode():
        for step, batch in enumerate(loader, start=1):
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
            print(
                f"{mode}: batch {step}/{len(loader)} ({len(predictions)}/{len(dataset)})",
                flush=True,
            )

    metrics = aggregate_scores(predictions, references)
    per_example = metrics.pop("per_example")
    validation_loss = loss_numerator / loss_tokens if loss_tokens else float("nan")
    metrics["validation_loss"] = validation_loss
    metrics["input_mode"] = mode
    metrics["mean_source_tokens"] = sum(len(row["input_ids"]) for row in dataset.rows) / len(
        dataset
    )
    return metrics, predictions, per_example, validation_loss


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample-file", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--tokenizer-model", default="Salesforce/codet5-small")
    parser.add_argument(
        "--tokenizer-revision",
        default="b1ee9570c289f21b5922b9c768a1ce12957bf968",
    )
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261130)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--num-beams", type=int, default=5)
    parser.add_argument("--max-new-tokens", type=int, default=128)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--bootstrap-samples", type=int, default=10000)
    parser.add_argument("--local-files-only", action="store_true", default=True)
    args = parser.parse_args()

    if args.batch_size < 1 or args.num_beams < 1 or args.max_new_tokens < 1:
        parser.error("batch size, beams and max new tokens must be positive")
    if not args.sample_file.is_file():
        raise FileNotFoundError(args.sample_file)
    if not args.model.is_dir():
        raise FileNotFoundError(f"Checkpoint directory not found: {args.model}")
    checkpoint_dir = _resolve_checkpoint(args.model)

    sample = json.loads(args.sample_file.read_text(encoding="utf-8"))
    if sample.get("test_split_read") is not False:
        raise ValueError("Paired sample does not certify that test was not read.")
    if sample.get("max_source_tokens") != 512:
        raise ValueError("Unexpected source token budget.")
    validation = sample.get("splits", {}).get("validation", {})
    if validation.get("split") != "validation":
        raise ValueError("Expected a validation-only sample.")

    records = [
        record
        for record in validation.get("examples", [])
        if record.get("commit_input_ids") is not None
    ]
    if len(records) != validation.get("paired_comparison_count"):
        raise ValueError("Paired comparison count does not match manifest.")
    if len(records) != 146:
        raise ValueError(f"Expected 146 paired validation commits, found {len(records)}.")
    if len({record["commit_id"] for record in records}) != len(records):
        raise ValueError("Duplicate commit IDs in validation pairs.")

    for record in records:
        choices = record.get("historical_inputs") or []
        selected = _historical_choice(record["commit_id"], len(choices), args.seed)
        record["selected_historical_input_index"] = selected
        record["selected_historical_chunk_index"] = int(choices[selected]["chunk_index"])

    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA requested but unavailable.")
    device = torch.device(
        "cuda"
        if args.device == "cuda" or (args.device == "auto" and torch.cuda.is_available())
        else "cpu"
    )
    print(f"Paired commits: {len(records)}")
    print(f"Checkpoint: {args.model}")
    print(f"Device: {device}")
    print("Loading pinned tokenizer from local cache only...")
    tokenizer = AutoTokenizer.from_pretrained(
        args.tokenizer_model,
        revision=args.tokenizer_revision,
        cache_dir=args.cache_dir,
        use_fast=True,
        local_files_only=True,
    )
    if tokenizer.vocab_size != sample.get("tokenizer_vocab_size"):
        raise ValueError("Tokenizer vocabulary does not match the prepared sample.")
    for record in records:
        decoded = tokenizer.decode(record["target_ids"], skip_special_tokens=True)
        if decoded != record["reference"]:
            raise ValueError(f"Reference/tokenizer mismatch for {record['commit_id']}.")

    print("Loading existing checkpoint (no training)...")
    model = AutoModelForSeq2SeqLM.from_pretrained(
        checkpoint_dir,
        local_files_only=True,
    )
    model.to(device)
    print("Checkpoint loaded. Evaluating historical windows first.")
    historical, historical_predictions, historical_per_example, _ = _evaluate_mode(
        model=model,
        tokenizer=tokenizer,
        records=records,
        mode="historical",
        batch_size=args.batch_size,
        num_beams=args.num_beams,
        max_new_tokens=args.max_new_tokens,
        device=device,
    )
    print("Evaluating complete-commit inputs.")
    commit_level, commit_predictions, commit_per_example, _ = _evaluate_mode(
        model=model,
        tokenizer=tokenizer,
        records=records,
        mode="commit_level",
        batch_size=args.batch_size,
        num_beams=args.num_beams,
        max_new_tokens=args.max_new_tokens,
        device=device,
    )
    paired = paired_bootstrap_intervals(
        commit_per_example,
        historical_per_example,
        samples=args.bootstrap_samples,
        seed=args.seed,
    )

    examples = []
    for record, historical_prediction, commit_prediction, hist_score, commit_score in zip(
        records,
        historical_predictions,
        commit_predictions,
        historical_per_example,
        commit_per_example,
        strict=True,
    ):
        examples.append(
            {
                "commit_id": record["commit_id"],
                "repository": record["repository"],
                "commit_hash": record["commit_hash"],
                "license": record["license"],
                "file_count": record["file_count"],
                "historical_chunk_count": record["historical_chunk_count"],
                "selected_historical_chunk_index": record["selected_historical_chunk_index"],
                "historical_input_tokens": len(
                    record["historical_inputs"][record["selected_historical_input_index"]][
                        "input_ids"
                    ]
                ),
                "commit_input_tokens": record["commit_input_token_count"],
                "target_tokens": len(record["target_ids"]),
                "reference": record["reference"],
                "historical_prediction": historical_prediction,
                "commit_level_prediction": commit_prediction,
                "historical_scores": hist_score,
                "commit_level_scores": commit_score,
            }
        )

    result = {
        "schema_version": 1,
        "created_utc": datetime.now(UTC).isoformat(),
        "experiment": "same_checkpoint_historical_single_window_vs_complete_commit",
        "split": "validation",
        "test_split_read": False,
        "training_performed": False,
        "sample_file": str(args.sample_file),
        "sample_sha256": _sha256(args.sample_file),
        "sample_size": len(records),
        "model": str(checkpoint_dir.resolve()),
        "tokenizer_model": args.tokenizer_model,
        "tokenizer_revision": args.tokenizer_revision,
        "tokenizer_vocab_size": tokenizer.vocab_size,
        "selection": {
            "historical_input": "one deterministic SHA-256-selected window per commit",
            "seed": args.seed,
            "same_commit_ids_for_both_modes": True,
        },
        "generation": {
            "batch_size": args.batch_size,
            "num_beams": args.num_beams,
            "num_return_sequences": 1,
            "max_new_tokens": args.max_new_tokens,
            "do_sample": False,
        },
        "runtime": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "transformers": __import__("transformers").__version__,
            "device": str(device),
        },
        "historical": historical,
        "commit_level": commit_level,
        "paired_bootstrap_commit_level_minus_historical": paired,
        "examples": examples,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print("\n===== PAIRED RESULT =====")
    print(
        json.dumps(
            {
                "historical": historical,
                "commit_level": commit_level,
                "paired_bootstrap_commit_level_minus_historical": paired,
                "output": str(args.output),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    del model
    if device.type == "cuda":
        torch.cuda.empty_cache()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
