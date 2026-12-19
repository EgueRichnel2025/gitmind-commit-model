from __future__ import annotations

import argparse
import json
import math
import os
import shutil
from collections.abc import Mapping
from functools import partial
from pathlib import Path
from typing import Any

import yaml
from transformers import (
    AutoModelForSeq2SeqLM,
    AutoTokenizer,
    DataCollatorForSeq2Seq,
    Seq2SeqTrainer,
    Seq2SeqTrainingArguments,
)

from gitmind_commit_model.training.checkpointing import (
    PersistentCheckpointCallback,
    StopAfterStepsCallback,
    is_complete_checkpoint,
    require_complete_checkpoint,
)
from gitmind_commit_model.training.hierarchical_t5 import (
    ChunkedT5ForConditionalGeneration,
    collate_commit_chunks,
)
from gitmind_commit_model.training.parquet_data import (
    CommitLevelParquetMapDataset,
    CommitLevelParquetStream,
    ParquetMapDataset,
    ParquetStream,
)

_DEFAULTS: dict[str, Any] = {
    "model_id": "Salesforce/codet5-small",
    "model_mode": "standard",
    "revision": "b1ee9570c289f21b5922b9c768a1ce12957bf968",
    "epochs": 3,
    "learning_rate": 5e-5,
    "weight_decay": 0.01,
    "warmup_ratio": 0.1,
    "batch_size": 2,
    "eval_batch_size": 1,
    "gradient_accumulation": 8,
    "max_target_length": 128,
    "save_steps": 2000,
    "eval_steps": 2000,
    "logging_steps": 100,
    "shuffle_buffer": 20_000,
    "device": "auto",
    "precision": "auto",
    "gradient_checkpointing": True,
    "dataloader_num_workers": 0,
}

_CONFIG_KEYS = set(_DEFAULTS)


def load_training_config(path: Path | None) -> dict[str, Any]:
    """Load and validate a flat YAML training profile."""
    if path is None:
        return {}
    with Path(path).open(encoding="utf-8") as stream:
        loaded = yaml.safe_load(stream) or {}
    if not isinstance(loaded, Mapping):
        raise ValueError("Training config must be a YAML mapping.")
    unknown = set(loaded) - _CONFIG_KEYS
    if unknown:
        raise ValueError(f"Unknown training config keys: {sorted(unknown)}")
    return dict(loaded)


def resolve_mixed_precision(
    *, cuda: bool, precision: str, bf16_supported: bool
) -> tuple[bool, bool]:
    """Return (bf16, fp16), preferring BF16 then FP16 for CUDA auto mode."""
    if precision not in {"auto", "fp32", "fp16", "bf16"}:
        raise ValueError("precision must be one of: auto, fp32, fp16, bf16")
    if precision == "bf16" and (not cuda or not bf16_supported):
        raise RuntimeError("bf16 was requested, but the selected GPU does not support it.")
    if precision == "fp16" and not cuda:
        raise RuntimeError("fp16 requires CUDA; use precision=fp32 on CPU.")
    if precision == "auto":
        return cuda and bf16_supported, cuda and not bf16_supported
    return precision == "bf16", precision == "fp16"


def resolve_bf16_support(
    *,
    cuda: bool,
    compute_capability: tuple[int, int] | None,
    runtime_supported: bool,
) -> bool:
    """Require native Ampere-or-newer BF16 support; ignore emulated support.

    Some PyTorch builds report BF16 support when emulation is available.
    Turing GPUs such as the Tesla T4 must use FP16 instead.
    """
    if not cuda or compute_capability is None:
        return False
    return compute_capability[0] >= 8 and runtime_supported


def resolve_tf32(
    *, cuda: bool, compute_capability: tuple[int, int] | None
) -> bool:
    """Enable TF32 only on CUDA GPUs with Ampere (8.0) or newer compute capability."""
    if not cuda or compute_capability is None:
        return False
    major, _minor = compute_capability
    return major >= 8


def load_split(path: Path, limit: int | None, *, model_mode: str = "standard"):
    """Create a random-access validation view without copying the corpus."""
    if model_mode == "hierarchical":
        return CommitLevelParquetMapDataset(path, limit=limit)
    return ParquetMapDataset(path, limit=limit)


def run_training(
    *,
    dataset_dir: Path,
    model_id: str,
    revision: str,
    output_dir: Path,
    cache_dir: Path | None,
    epochs: float,
    learning_rate: float,
    batch_size: int,
    gradient_accumulation: int,
    max_target_length: int,
    save_steps: int,
    eval_steps: int,
    logging_steps: int,
    max_train_samples: int | None = None,
    max_eval_samples: int | None = None,
    stop_after_steps: int | None = None,
    model_mode: str = "standard",
    resume_from_checkpoint: str | None = None,
    persistent_checkpoint_dir: Path | None = None,
    cpu: bool = False,
    shuffle_buffer: int = 20_000,
    weight_decay: float = 0.01,
    warmup_ratio: float = 0.1,
    eval_batch_size: int = 1,
    device: str = "auto",
    precision: str = "auto",
    gradient_checkpointing: bool = True,
    dataloader_num_workers: int = 0,
):
    import torch

    if model_mode not in {"standard", "hierarchical"}:
        raise ValueError("model_mode must be one of: standard, hierarchical")
    if dataloader_num_workers != 0:
        raise ValueError(
            "ParquetStream currently requires dataloader_num_workers=0 "
            "to preserve exact row limits and avoid duplicated samples."
        )
    if device not in {"auto", "cpu", "cuda"}:
        raise ValueError("device must be one of: auto, cpu, cuda")
    if precision not in {"auto", "fp32", "fp16", "bf16"}:
        raise ValueError("precision must be one of: auto, fp32, fp16, bf16")

    cuda_available = torch.cuda.is_available()
    if cpu or device == "cpu":
        cuda = False
    elif device == "cuda":
        if not cuda_available:
            raise RuntimeError("The cloud profile requires CUDA, but no CUDA GPU is available.")
        cuda = True
    else:
        cuda = cuda_available

    if model_mode == "hierarchical":
        train = CommitLevelParquetStream(
            dataset_dir / "train",
            shuffle_buffer=shuffle_buffer,
            limit=max_train_samples,
        )
        valid = load_split(
            dataset_dir / "validation", max_eval_samples, model_mode=model_mode
        )
    else:
        train = ParquetStream(
            dataset_dir / "train", shuffle_buffer=shuffle_buffer, limit=max_train_samples
        )
        valid = load_split(dataset_dir / "validation", max_eval_samples)
    if train.total_rows < 1 or len(valid) < 1:
        raise ValueError("Both train and validation splits must contain at least one row.")

    tok = AutoTokenizer.from_pretrained(
        model_id,
        revision=revision,
        cache_dir=str(cache_dir) if cache_dir else None,
        use_fast=True,
    )
    model_class = (
        ChunkedT5ForConditionalGeneration
        if model_mode == "hierarchical"
        else AutoModelForSeq2SeqLM
    )
    model = model_class.from_pretrained(
        model_id, revision=revision, cache_dir=str(cache_dir) if cache_dir else None
    )
    model.config.use_cache = False

    compute_capability = torch.cuda.get_device_capability(0) if cuda else None
    bf16_supported = resolve_bf16_support(
        cuda=cuda,
        compute_capability=compute_capability,
        runtime_supported=torch.cuda.is_bf16_supported() if cuda else False,
    )
    bf16, fp16 = resolve_mixed_precision(
        cuda=cuda, precision=precision, bf16_supported=bf16_supported
    )
    tf32 = resolve_tf32(cuda=cuda, compute_capability=compute_capability)
    use_gradient_checkpointing = cuda and gradient_checkpointing
    if use_gradient_checkpointing:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()

    if model_mode == "hierarchical":
        collator = partial(
            collate_commit_chunks,
            pad_token_id=tok.pad_token_id,
            label_pad_token_id=-100,
            pad_to_multiple_of=8 if cuda else None,
        )
    else:
        collator = DataCollatorForSeq2Seq(
            tokenizer=tok,
            model=model,
            padding=True,
            label_pad_token_id=-100,
            pad_to_multiple_of=8 if cuda else None,
        )
    world_size = int(os.environ.get('WORLD_SIZE', '1'))
    if world_size < 1:
        raise ValueError('WORLD_SIZE must be at least 1.')
    global_batch_size = batch_size * gradient_accumulation * world_size
    steps_per_epoch = math.ceil(train.total_rows / global_batch_size)
    max_steps = max(1, math.ceil(steps_per_epoch * epochs))
    if stop_after_steps is not None:
        if not isinstance(stop_after_steps, int) or stop_after_steps < 1:
            raise ValueError("stop_after_steps must be a positive integer")
        if stop_after_steps > max_steps:
            raise ValueError(
                f"stop_after_steps ({stop_after_steps}) exceeds the planned "
                f"training horizon ({max_steps})."
            )
    args = Seq2SeqTrainingArguments(
        output_dir=str(output_dir),
        max_steps=max_steps,
        num_train_epochs=epochs,
        learning_rate=learning_rate,
        weight_decay=weight_decay,
        warmup_ratio=warmup_ratio,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=eval_batch_size,
        gradient_accumulation_steps=gradient_accumulation,
        eval_strategy="steps",
        eval_steps=eval_steps,
        save_strategy="steps",
        save_steps=save_steps,
        save_total_limit=3,
        logging_steps=logging_steps,
        predict_with_generate=False,
        generation_max_length=max_target_length,
        bf16=bf16,
        fp16=fp16,
        tf32=tf32,
        gradient_checkpointing=use_gradient_checkpointing,
        optim="adamw_torch",
        dataloader_num_workers=dataloader_num_workers,
        dataloader_pin_memory=cuda,
        report_to="none",
        # In segmented mode, the previous best-checkpoint path may refer to
        # another Kaggle session filesystem. Keep the resumed segment weights.
        load_best_model_at_end=stop_after_steps is None,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        save_safetensors=True,
        save_only_model=False,
        seed=42,
        data_seed=42,
        use_cpu=not cuda,
        ddp_find_unused_parameters=False,
        accelerator_config={"dispatch_batches": False},
    )
    print(
        "Training hardware: "
        f"gpu={torch.cuda.get_device_name(0) if cuda else 'CPU'}, "
        f"compute_capability={compute_capability}, "
        f"precision={'bf16' if bf16 else 'fp16' if fp16 else 'fp32'}, "
        f"tf32={tf32}",
        flush=True,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    callbacks = []
    if stop_after_steps is not None:
        callbacks.append(StopAfterStepsCallback(stop_after_steps))
    if persistent_checkpoint_dir is not None:
        callbacks.append(PersistentCheckpointCallback(persistent_checkpoint_dir, keep=2))

    if resume_from_checkpoint:
        resume_path = Path(resume_from_checkpoint)

        if not resume_path.is_dir():
            raise FileNotFoundError(
                f"Resume checkpoint does not exist: {resume_path}"
            )

        marker = resume_path / "_GITMIND_COMPLETE.json"

        persistent_root = (
            Path(persistent_checkpoint_dir).resolve()
            if persistent_checkpoint_dir is not None
            else None
        )

        is_persistent_resume = (
            persistent_root is not None
            and resume_path.resolve().is_relative_to(persistent_root)
        )

        if is_persistent_resume or marker.exists():
            require_complete_checkpoint(resume_path)

        if marker.exists():
            local_resume = output_dir / resume_path.name

            if resume_path.resolve() != local_resume.resolve():
                from accelerate import PartialState
                import torch.distributed as dist

                distributed_state = PartialState()
                copy_error = None

                if distributed_state.is_main_process:
                    staging = (
                        output_dir
                        / f".{resume_path.name}.resume-copying"
                    )

                    try:
                        if staging.exists():
                            shutil.rmtree(staging)

                        if local_resume.exists():
                            if local_resume.is_dir():
                                shutil.rmtree(local_resume)
                            else:
                                local_resume.unlink()

                        shutil.copytree(resume_path, staging)
                        require_complete_checkpoint(staging)
                        os.replace(staging, local_resume)
                        require_complete_checkpoint(local_resume)

                        print(
                            "[GitMind] Resume checkpoint copié et vérifié "
                            f"par le processus principal : {local_resume}",
                            flush=True,
                        )

                    except Exception as exc:
                        if staging.exists():
                            shutil.rmtree(staging, ignore_errors=True)
                        copy_error = f"{type(exc).__name__}: {exc}"

                if distributed_state.num_processes > 1:
                    if not dist.is_initialized():
                        raise RuntimeError(
                            "Distributed process group not initialized "
                            "during checkpoint recovery."
                        )

                    payload = [copy_error]
                    dist.broadcast_object_list(
                        payload,
                        src=0,
                        device=distributed_state.device,
                    )
                    copy_error = payload[0]

                if copy_error is not None:
                    raise OSError(
                        f"Resume checkpoint copy failed: {copy_error}"
                    )

                require_complete_checkpoint(local_resume)
                resume_from_checkpoint = str(local_resume)

    metadata = {
        "dataset_dir": str(dataset_dir.resolve()),
        "model_mode": model_mode,
        "dataset_reader": (
            "commit_level_parquet_stream_trainable_only"
            if model_mode == "hierarchical"
            else "parquet_stream"
        ),
        "train_examples": train.total_rows,
        "validation_examples": len(valid),
        "model_id": model_id,
        "model_revision": revision,
        "device": "cuda" if cuda else "cpu",
        "world_size": world_size,
        "global_batch_size": global_batch_size,
        "gpu": torch.cuda.get_device_name(0) if cuda else None,
        "compute_capability": list(compute_capability) if compute_capability else None,
        "precision": "bf16" if bf16 else "fp16" if fp16 else "fp32",
        "tf32": tf32,
        "batch_size": batch_size,
        "eval_batch_size": eval_batch_size,
        "gradient_accumulation": gradient_accumulation,
        "gradient_checkpointing": use_gradient_checkpointing,
        "epochs": epochs,
        "max_steps": max_steps,
        "stop_after_steps": stop_after_steps,
        "load_best_model_at_end": stop_after_steps is None,
        "train_reader": (
            "commit_level_parquet_stream_trainable_only"
            if model_mode == "hierarchical"
            else "pyarrow_row_group_stream"
        ),
        "shuffle_buffer": shuffle_buffer,
        "persistent_checkpoint_dir": (
            str(Path(persistent_checkpoint_dir).resolve())
            if persistent_checkpoint_dir is not None
            else None
        ),
    }
    if int(os.environ.get("RANK", "0")) == 0:
        (output_dir / "run_config.json").write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
        )
    trainer = Seq2SeqTrainer(
        model=model,
        args=args,
        train_dataset=train,
        eval_dataset=valid,
        data_collator=collator,
        processing_class=tok,
        callbacks=callbacks,
    )

    if fp16:
        trainer.accelerator.scaler = torch.amp.GradScaler(
            "cuda",
            init_scale=4096.0,
            growth_factor=2.0,
            backoff_factor=0.5,
            growth_interval=2000,
        )
        print(
            "[GitMind] FP16 GradScaler initialisé à 4096.",
            flush=True,
        )

    result = trainer.train(resume_from_checkpoint=resume_from_checkpoint)
    trainer.save_model(str(output_dir / "best-or-final"))
    if int(os.environ.get("RANK", "0")) == 0:
        tok.save_pretrained(output_dir / "best-or-final")
    trainer.save_state()
    trainer.log_metrics("train", result.metrics)
    trainer.save_metrics("train", result.metrics)
    return metadata


def main():
    parser = argparse.ArgumentParser(description="Fine-tune GitMind CodeT5 from Parquet shards.")
    parser.add_argument(
        "--config", type=Path, help="Optional YAML profile (for example the Colab profile)."
    )
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/runs/codet5-small"))
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--model-id")
    parser.add_argument("--model-mode", choices=("standard", "hierarchical"))
    parser.add_argument("--revision")
    parser.add_argument("--epochs", type=float)
    parser.add_argument("--learning-rate", type=float)
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--eval-batch-size", type=int)
    parser.add_argument("--gradient-accumulation", type=int)
    parser.add_argument("--max-target-length", type=int)
    parser.add_argument("--save-steps", type=int)
    parser.add_argument("--eval-steps", type=int)
    parser.add_argument("--logging-steps", type=int)
    parser.add_argument("--max-train-samples", type=int)
    parser.add_argument("--max-eval-samples", type=int)
    parser.add_argument("--stop-after-steps", type=int, help="Gracefully stop at this absolute optimizer step while preserving the full scheduler horizon.")
    parser.add_argument("--resume-from-checkpoint")
    parser.add_argument(
        "--persistent-checkpoint-dir",
        type=Path,
        help="Persistent destination; completed Trainer checkpoints are copied and verified here.",
    )
    parser.add_argument("--shuffle-buffer", type=int)
    parser.add_argument("--weight-decay", type=float)
    parser.add_argument("--warmup-ratio", type=float)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"))
    parser.add_argument("--precision", choices=("auto", "fp32", "fp16", "bf16"))
    parser.add_argument("--dataloader-num-workers", type=int)
    parser.add_argument("--no-gradient-checkpointing", action="store_true")
    parser.add_argument(
        "--cpu", action="store_true", help="Force CPU; overrides the selected profile."
    )
    args = parser.parse_args()

    config = {**_DEFAULTS, **load_training_config(args.config)}
    values = {
        key: getattr(args, key)
        for key in _CONFIG_KEYS
        if hasattr(args, key) and getattr(args, key) is not None
    }
    values["model_id"] = values.pop("model_id", config["model_id"])
    values["revision"] = values.pop("revision", config["revision"])
    for key, value in values.items():
        config[key] = value
    if args.cpu:
        config["device"] = "cpu"
    if args.no_gradient_checkpointing:
        config["gradient_checkpointing"] = False

    try:
        run_training(
            dataset_dir=args.dataset_dir,
            model_id=config["model_id"],
            revision=config["revision"],
            output_dir=args.output_dir,
            cache_dir=args.cache_dir,
            epochs=config["epochs"],
            learning_rate=config["learning_rate"],
            batch_size=config["batch_size"],
            gradient_accumulation=config["gradient_accumulation"],
            max_target_length=config["max_target_length"],
            save_steps=config["save_steps"],
            eval_steps=config["eval_steps"],
            logging_steps=config["logging_steps"],
            max_train_samples=args.max_train_samples,
            max_eval_samples=args.max_eval_samples,
            stop_after_steps=args.stop_after_steps,
            model_mode=config["model_mode"],
            resume_from_checkpoint=args.resume_from_checkpoint,
            persistent_checkpoint_dir=args.persistent_checkpoint_dir,
            shuffle_buffer=config["shuffle_buffer"],
            weight_decay=config["weight_decay"],
            warmup_ratio=config["warmup_ratio"],
            eval_batch_size=config["eval_batch_size"],
            device=config["device"],
            precision=config["precision"],
            gradient_checkpointing=config["gradient_checkpointing"],
            dataloader_num_workers=config["dataloader_num_workers"],
        )
    finally:  # GITMIND_NCCL_CLEANUP
        try:
            import torch.distributed as dist

            if dist.is_available() and dist.is_initialized():
                dist.destroy_process_group()
                print(
                    "[GitMind] Process group NCCL détruit proprement.",
                    flush=True,
                )
        except Exception as cleanup_error:
            print(
                f"[GitMind] Échec du nettoyage NCCL: {cleanup_error!r}",
                flush=True,
            )


if __name__ == "__main__":
    main()
