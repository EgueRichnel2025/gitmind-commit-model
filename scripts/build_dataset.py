"""Build the processed CommitChronicle dataset with resumable Parquet shards."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import yaml

from gitmind_commit_model.data.dataset_pipeline import (
    DatasetBuildLock,
    DatasetBuildRegistry,
    build_dataset_split,
    ensure_split_predecessors_completed,
    validate_split_isolation,
)
from gitmind_commit_model.data.filtering import FILTERING_POLICY_METADATA
from gitmind_commit_model.data.real_commit_experiment import FastTokenizerAdapter
from gitmind_commit_model.data.records import SUPPORTED_LICENSES
from gitmind_commit_model.data.source_parquet_stream import iter_parquet_rows_from_offset


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build tokenized, repository-isolated CommitChronicle Parquet shards."
    )
    parser.add_argument("--config", default="configs/data.yaml")
    parser.add_argument("--model-config", default="configs/model.yaml")
    parser.add_argument("--model", default=None)
    parser.add_argument(
        "--revision",
        required=True,
        help="Immutable Hugging Face dataset commit SHA.",
    )
    parser.add_argument("--splits", nargs="+", choices=("train", "validation", "test"))
    parser.add_argument("--output-dir", default="data/processed/commit_chronicle")
    parser.add_argument("--checkpoint-every", type=int, default=5_000)
    parser.add_argument("--progress-every", type=int, default=1_000)
    parser.add_argument("--stream-timeout-seconds", type=int, default=7_200)
    parser.add_argument("--stream-max-retries", type=int, default=10)
    parser.add_argument("--max-rows-per-split", type=int, default=None)
    parser.add_argument(
        "--source-parquet-metadata",
        type=Path,
        default=None,
        help="Use a row-group-aware Parquet manifest to resume without replaying earlier shards.",
    )
    parser.add_argument("--source-validation-parquet-metadata", type=Path, default=None)
    parser.add_argument("--source-test-parquet-metadata", type=Path, default=None)
    return parser.parse_args()


def load_yaml(path: str) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def main() -> None:
    args = parse_args()
    if re.fullmatch(r"[0-9a-fA-F]{40}", args.revision) is None:
        raise ValueError("--revision must be an immutable 40-character Git commit SHA.")
    if args.checkpoint_every < 1 or args.progress_every < 1:
        raise ValueError("Checkpoint and progress intervals must be positive.")
    if args.stream_timeout_seconds < 1 or args.stream_max_retries < 1:
        raise ValueError("Stream timeout and retry count must be positive.")
    if args.max_rows_per_split is not None and args.max_rows_per_split < 1:
        raise ValueError("--max-rows-per-split must be positive.")

    data_config = load_yaml(args.config)
    model_config = load_yaml(args.model_config)
    primary = data_config["primary"]
    model = args.model or model_config["model"]["pretrained_checkpoint"]
    tokenization = model_config["tokenization"]
    chunking = model_config["chunking"]

    approved = set(primary["license_policy"]["approved_values"])
    if approved != set(SUPPORTED_LICENSES):
        raise ValueError("Configured license allowlist does not match records.py.")

    try:
        from aiohttp import ClientTimeout
        from datasets import DownloadConfig, load_dataset
        from transformers import AutoTokenizer
    except ImportError as error:
        raise SystemExit(
            'Install experiment dependencies with: python -m pip install -e ".[experiment]"'
        ) from error

    tokenizer = AutoTokenizer.from_pretrained(model, use_fast=True)
    if not getattr(tokenizer, "is_fast", False):
        raise RuntimeError("A fast tokenizer is required for reproducible chunking.")
    tokenizer_adapter = FastTokenizerAdapter(tokenizer)

    max_source_tokens = int(tokenization["source_max_length"])
    max_target_tokens = int(tokenization["target_max_length"])
    overlap_tokens = int(chunking["overlap_tokens"])
    chunking_strategy = str(chunking.get("strategy", "per_file_token_windows"))
    if chunking_strategy not in {"per_file_token_windows", "commit_level_fit_only"}:
        raise ValueError(f"Unsupported chunking strategy: {chunking_strategy}")
    if tokenizer.model_max_length < max_source_tokens:
        raise ValueError("Configured source budget exceeds the tokenizer model limit.")

    split_map = primary["splits"]
    requested_splits = set(args.splits or split_map)
    unknown = requested_splits - set(split_map)
    if unknown:
        raise ValueError(f"Unknown splits: {sorted(unknown)}")
    # Always keep the official source order: train, validation, then test.
    selected_splits = [name for name in split_map if name in requested_splits]
    license_review_required = bool(primary["license_policy"].get("require_review", True))
    allow_training_before_review = bool(
        primary["license_policy"].get("allow_training_before_review", False)
    )

    dataset_metadata = {
        "dataset": primary["repository"],
        "configuration": primary["configuration"],
        "revision": args.revision,
        "commit_identity_policy": "global_git_object_hash_v1",
        "input_signature_split_policy": "first_official_split_wins_exact_input_v1",
        "expected_splits": list(split_map),
        "model": model,
        "tokenizer": type(tokenizer).__name__,
        "tokenizer_vocab_size": len(tokenizer),
        "max_source_tokens": max_source_tokens,
        "max_target_tokens": max_target_tokens,
        "overlap_tokens": overlap_tokens,
        "chunking_strategy": chunking_strategy,
        "preprocessing_policy": FILTERING_POLICY_METADATA,
        "approved_licenses": sorted(approved),
        "license_review_required": license_review_required,
        "license_review_status": "pending" if license_review_required else "not_required",
        "training_authorized": (not license_review_required) or allow_training_before_review,
        "datasets_version": version("datasets"),
        "transformers_version": version("transformers"),
        "pyarrow_version": version("pyarrow"),
    }
    fingerprint = hashlib.sha256(
        json.dumps(dataset_metadata, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

    output_directory = Path(args.output_dir)
    output_directory.mkdir(parents=True, exist_ok=True)
    build_lock = DatasetBuildLock(output_directory / ".build.lock")
    build_lock.acquire()
    registry = None
    started_at = datetime.now(UTC).isoformat()

    try:
        registry = DatasetBuildRegistry(output_directory / "registry.sqlite3", fingerprint)
        print("=" * 72)
        print("GITMIND COMMIT MODEL — DATASET BUILD")
        print("=" * 72)
        print("Dataset :", primary["repository"])
        print("Revision :", args.revision)
        print("Tokenizer :", model)
        print("Output :", output_directory.resolve())

        for split in selected_splits:
            ensure_split_predecessors_completed(registry, split, list(split_map))
            source_split = split_map[split]
            print(f"\n{'=' * 72}\nPARTITION : {split.upper()}\n{'=' * 72}")
            state_before_build = registry.split_state(split)
            stream_start_row = int(state_before_build["rows_examined"])
            source_metadata_by_split = {
                "train": args.source_parquet_metadata,
                "validation": args.source_validation_parquet_metadata,
                "test": args.source_test_parquet_metadata,
            }
            source_metadata = source_metadata_by_split.get(split)
            if source_metadata is not None:
                print(
                    "Reprise Parquet/HF Hub depuis la ligne source :",
                    f"{stream_start_row:,}",
                )
                stream = iter_parquet_rows_from_offset(
                    source_metadata,
                    revision=args.revision,
                    start_row=stream_start_row,
                    split=source_split,
                    cache_dir=output_directory.parent / "hf-cache",
                )
            else:
                stream_start_row = 0
                stream = load_dataset(
                    primary["repository"],
                    primary["configuration"],
                    split=source_split,
                    streaming=True,
                    revision=args.revision,
                    download_config=DownloadConfig(max_retries=args.stream_max_retries),
                    storage_options={
                        "client_kwargs": {
                            "timeout": ClientTimeout(
                                total=args.stream_timeout_seconds,
                                connect=180,
                                sock_connect=120,
                                sock_read=3_600,
                            )
                        }
                    },
                )
            split_metadata = {
                **dataset_metadata,
                "split": split,
                "source_split": source_split,
            }
            state = build_dataset_split(
                stream=stream,
                tokenizer=tokenizer_adapter,
                split=split,
                registry=registry,
                output_directory=output_directory,
                metadata=split_metadata,
                max_source_tokens=max_source_tokens,
                overlap_tokens=overlap_tokens,
                max_target_tokens=max_target_tokens,
                chunking_strategy=chunking_strategy,
                checkpoint_every=args.checkpoint_every,
                progress_every=args.progress_every,
                max_rows=args.max_rows_per_split,
                stream_start_row=stream_start_row,
            )
            print("État :", json.dumps(state, ensure_ascii=False, indent=2))

        repository_counts = validate_split_isolation(registry)
        registry.write_manifest(
            output_directory,
            {
                **dataset_metadata,
                "selected_splits": selected_splits,
                "started_at_utc": started_at,
                "updated_at_utc": datetime.now(UTC).isoformat(),
                "repository_counts": repository_counts,
            },
        )
        print("\nConstruction terminée pour les partitions sélectionnées.")
        print("Répartition des dépôts :", repository_counts)
        print("Manifeste :", output_directory / "manifest.json")
    finally:
        if registry is not None:
            registry.close()
        build_lock.release()


if __name__ == "__main__":
    main()
