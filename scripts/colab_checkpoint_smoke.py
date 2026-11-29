"""Exercise persistent checkpoint write/verify/restore on a mounted Colab Drive.

This uses a tiny randomly initialized T5 model and synthetic rows only. It does
not download CodeT5, read the GitMind corpus, or modify existing checkpoints.
"""

from __future__ import annotations

import argparse
import shutil
import tempfile
from pathlib import Path

import torch
from torch.utils.data import Dataset
from transformers import T5Config, T5ForConditionalGeneration, Trainer, TrainingArguments

from gitmind_commit_model.training.checkpointing import (
    PersistentCheckpointCallback,
    is_complete_checkpoint,
    require_complete_checkpoint,
)


class TinySyntheticDataset(Dataset):
    def __len__(self) -> int:
        return 8

    def __getitem__(self, index: int) -> dict[str, torch.Tensor]:
        input_ids = torch.tensor([2 + index, 3 + index, 4 + index, 1]) % 32
        return {
            "input_ids": input_ids,
            "attention_mask": torch.ones_like(input_ids),
            "labels": torch.tensor([5 + index, 6 + index, 1]) % 32,
        }


def build_tiny_model() -> T5ForConditionalGeneration:
    return T5ForConditionalGeneration(
        T5Config(
            vocab_size=32,
            d_model=32,
            d_ff=64,
            num_layers=1,
            num_decoder_layers=1,
            num_heads=2,
            dropout_rate=0.0,
            pad_token_id=0,
            eos_token_id=1,
            decoder_start_token_id=0,
        )
    )


def make_training_args(output: Path, max_steps: int) -> TrainingArguments:
    return TrainingArguments(
        output_dir=str(output),
        max_steps=max_steps,
        per_device_train_batch_size=2,
        learning_rate=1e-3,
        logging_steps=1,
        save_steps=1,
        save_strategy="steps",
        eval_strategy="no",
        report_to="none",
        use_cpu=True,
        disable_tqdm=True,
        save_total_limit=3,
        save_only_model=False,
        dataloader_num_workers=0,
        seed=31415,
        data_seed=31415,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--checkpoint-dir",
        type=Path,
        required=True,
        help="Mounted persistent folder, e.g. /content/drive/MyDrive/GitMind/checkpoints",
    )
    args = parser.parse_args()

    checkpoint_root = args.checkpoint_dir.expanduser().resolve()
    checkpoint_root.mkdir(parents=True, exist_ok=True)
    smoke_root = checkpoint_root / "_gitmind-drive-smoke-test"
    if smoke_root.exists():
        if smoke_root.is_symlink() or not smoke_root.is_dir():
            raise RuntimeError(f"Refusing to replace non-directory smoke path: {smoke_root}")
        shutil.rmtree(smoke_root)
    smoke_root.mkdir()

    local_root = Path(tempfile.mkdtemp(prefix="gitmind-checkpoint-smoke-"))
    local_run = local_root / "initial-run"
    restore_run = local_root / "resumed-run"
    print("Checkpoint test Drive:", smoke_root)
    print("Local temporary work:", local_root)
    print("Model: tiny random T5 (32-token vocabulary); data: 8 synthetic rows")

    try:
        first = Trainer(
            model=build_tiny_model(),
            args=make_training_args(local_run, max_steps=2),
            train_dataset=TinySyntheticDataset(),
            callbacks=[PersistentCheckpointCallback(smoke_root, keep=2)],
        )
        first.train()

        persistent_checkpoint = smoke_root / "checkpoint-2"
        require_complete_checkpoint(persistent_checkpoint)
        required = (
            "model.safetensors",
            "optimizer.pt",
            "scheduler.pt",
            "rng_state.pth",
            "trainer_state.json",
        )
        missing = [name for name in required if not (persistent_checkpoint / name).is_file()]
        if missing:
            raise RuntimeError(f"Persistent checkpoint is missing required files: {missing}")
        print("PASS — checkpoint-2 is present on Drive and its SHA-256 inventory matches.")

        # Mirror runner behavior: copy the verified Drive checkpoint to local disk.
        restore_run.mkdir(parents=True)
        local_checkpoint = restore_run / "checkpoint-2"
        shutil.copytree(persistent_checkpoint, local_checkpoint)
        if not is_complete_checkpoint(local_checkpoint):
            raise RuntimeError("Restored local checkpoint failed SHA-256 verification.")
        print("PASS — checkpoint-2 copied back locally and verified.")

        resumed = Trainer(
            model=build_tiny_model(),
            args=make_training_args(restore_run, max_steps=3),
            train_dataset=TinySyntheticDataset(),
            callbacks=[PersistentCheckpointCallback(smoke_root, keep=2)],
        )
        result = resumed.train(resume_from_checkpoint=str(local_checkpoint))
        if resumed.state.global_step != 3 or result.global_step != 3:
            raise RuntimeError(f"Unexpected resumed global step: {resumed.state.global_step}")
        require_complete_checkpoint(smoke_root / "checkpoint-3")
        print("PASS — training resumed from step 2 and finished step 3.")
        print("PASS — checkpoint-3 was synchronized and verified on Drive.")
        print("DRIVE CHECKPOINT ROUND-TRIP: SUCCESS")
        shutil.rmtree(smoke_root)
        print("Temporary Drive smoke-test files removed.")
        return 0
    except Exception:
        print("DRIVE CHECKPOINT ROUND-TRIP: FAILED")
        print("Smoke-test artifacts were left at:", smoke_root)
        raise
    finally:
        shutil.rmtree(local_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
