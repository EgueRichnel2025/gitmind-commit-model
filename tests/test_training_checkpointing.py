import json

import pytest

from gitmind_commit_model.training.checkpointing import (
    PersistentCheckpointCallback,
    StopAfterStepsCallback,
    is_complete_checkpoint,
    require_complete_checkpoint,
    sync_checkpoint,
)


def make_checkpoint(root, step, *, state=True):
    path = root / f"checkpoint-{step}"
    path.mkdir(parents=True)
    (path / "model.safetensors").write_bytes(f"model-{step}".encode())
    (path / "optimizer.pt").write_bytes(f"optimizer-{step}".encode())
    (path / "scheduler.pt").write_bytes(f"scheduler-{step}".encode())
    (path / "rng_state.pth").write_bytes(f"rng-{step}".encode())
    if state:
        (path / "trainer_state.json").write_text(
            json.dumps({"global_step": step}), encoding="utf-8"
        )
    return path


def test_sync_checkpoint_publishes_only_verified_complete_copy(tmp_path):
    source_root = tmp_path / "local"
    remote_root = tmp_path / "persistent"
    source = make_checkpoint(source_root, 12)

    published = sync_checkpoint(source, remote_root)

    assert published == remote_root / "checkpoint-12"
    assert is_complete_checkpoint(published)
    assert (published / "optimizer.pt").read_bytes() == (source / "optimizer.pt").read_bytes()
    assert not list(remote_root.glob("*.uploading"))
    assert not list(remote_root.glob(".checkpoint-*.uploading"))


def test_sync_rejects_checkpoint_before_trainer_state_is_written(tmp_path):
    source = make_checkpoint(tmp_path / "local", 3, state=False)
    with pytest.raises(RuntimeError, match="not fully written"):
        sync_checkpoint(source, tmp_path / "persistent")
    assert not (tmp_path / "persistent" / "checkpoint-3").exists()


def test_integrity_check_detects_modified_persistent_file(tmp_path):
    source = make_checkpoint(tmp_path / "local", 4)
    published = sync_checkpoint(source, tmp_path / "persistent")
    assert is_complete_checkpoint(published)
    (published / "optimizer.pt").write_bytes(b"truncated")
    assert not is_complete_checkpoint(published)


def test_sync_keeps_only_newest_complete_checkpoints(tmp_path):
    source_root = tmp_path / "local"
    remote_root = tmp_path / "persistent"
    for step in (2, 4, 6):
        sync_checkpoint(make_checkpoint(source_root, step), remote_root, keep=2)
    assert sorted(p.name for p in remote_root.glob("checkpoint-*")) == [
        "checkpoint-4",
        "checkpoint-6",
    ]
    assert all(is_complete_checkpoint(p) for p in remote_root.glob("checkpoint-*"))


def test_callback_syncs_trainer_checkpoint_after_save(tmp_path):
    source_root = tmp_path / "output"
    destination = tmp_path / "drive"
    make_checkpoint(source_root, 8)
    callback = PersistentCheckpointCallback(destination)

    class Args:
        output_dir = str(source_root)

    class State:
        global_step = 8

    control = object()
    assert callback.on_save(Args(), State(), control) is control
    assert is_complete_checkpoint(destination / "checkpoint-8")


def test_real_trainer_checkpoint_can_resume_from_persistent_copy(tmp_path):
    import torch
    from torch.utils.data import Dataset
    from transformers import T5Config, T5ForConditionalGeneration, Trainer, TrainingArguments

    class TinyDataset(Dataset):
        def __len__(self):
            return 8

        def __getitem__(self, index):
            ids = torch.tensor([2 + index, 3 + index, 4 + index, 1]) % 32
            return {
                "input_ids": ids,
                "attention_mask": torch.ones_like(ids),
                "labels": torch.tensor([5 + index, 6 + index, 1]) % 32,
            }

    def model():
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

    local_output = tmp_path / "trainer-output"
    persistent = tmp_path / "drive-checkpoints"
    common = dict(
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
    )
    first = Trainer(
        model=model(),
        args=TrainingArguments(output_dir=str(local_output), max_steps=2, **common),
        train_dataset=TinyDataset(),
        callbacks=[PersistentCheckpointCallback(persistent)],
    )
    first.train()

    saved = persistent / "checkpoint-2"
    assert is_complete_checkpoint(saved)
    required = (
        "model.safetensors",
        "optimizer.pt",
        "scheduler.pt",
        "rng_state.pth",
        "trainer_state.json",
    )
    for name in required:
        assert (saved / name).is_file()

    resumed = Trainer(
        model=model(),
        args=TrainingArguments(output_dir=str(local_output), max_steps=3, **common),
        train_dataset=TinyDataset(),
        callbacks=[PersistentCheckpointCallback(persistent)],
    )
    result = resumed.train(resume_from_checkpoint=str(saved))
    assert resumed.state.global_step == 3
    assert result.global_step == 3
    assert is_complete_checkpoint(persistent / "checkpoint-3")


def test_persistent_resume_requires_completion_marker(tmp_path):
    incomplete = make_checkpoint(tmp_path / "drive", 9)
    with pytest.raises(RuntimeError, match="no completion marker"):
        require_complete_checkpoint(incomplete)


def test_persistent_resume_rejects_corrupted_checkpoint(tmp_path):
    source = make_checkpoint(tmp_path / "local", 10)
    published = sync_checkpoint(source, tmp_path / "drive")
    (published / "model.safetensors").write_bytes(b"broken")
    with pytest.raises(RuntimeError, match="integrity verification"):
        require_complete_checkpoint(published)



def test_stop_after_steps_callback_forces_save_only_at_target():
    callback = StopAfterStepsCallback(12)

    class State:
        global_step = 11

    class Control:
        should_evaluate = False
        should_save = False
        should_training_stop = False

    control = Control()
    callback.on_step_end(None, State(), control)
    assert not control.should_training_stop
    assert not control.should_save

    State.global_step = 12
    callback.on_step_end(None, State(), control)
    assert control.should_training_stop
    assert control.should_save


def test_segmented_training_resumes_to_same_absolute_scheduler_horizon(tmp_path):
    import torch
    from torch.utils.data import Dataset
    from transformers import T5Config, T5ForConditionalGeneration, Trainer, TrainingArguments

    class TinyDataset(Dataset):
        def __len__(self):
            return 8

        def __getitem__(self, index):
            ids = torch.tensor([2 + index, 3 + index, 4 + index, 1]) % 32
            return {
                "input_ids": ids,
                "attention_mask": torch.ones_like(ids),
                "labels": torch.tensor([5 + index, 6 + index, 1]) % 32,
            }

    def model():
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

    local_output = tmp_path / "segmented-output"
    persistent = tmp_path / "segmented-checkpoints"
    common = dict(
        output_dir=str(local_output),
        max_steps=4,  # Fixed full-run horizon; do not reset per segment.
        per_device_train_batch_size=2,
        learning_rate=1e-3,
        logging_steps=1,
        save_steps=4,
        save_strategy="steps",
        eval_strategy="no",
        report_to="none",
        use_cpu=True,
        disable_tqdm=True,
        save_total_limit=3,
        save_only_model=False,
        dataloader_num_workers=0,
    )

    first = Trainer(
        model=model(),
        args=TrainingArguments(**common),
        train_dataset=TinyDataset(),
        callbacks=[
            StopAfterStepsCallback(2),
            PersistentCheckpointCallback(persistent),
        ],
    )
    first.train()
    saved = persistent / "checkpoint-2"
    assert first.state.global_step == 2
    assert is_complete_checkpoint(saved)

    resumed = Trainer(
        model=model(),
        args=TrainingArguments(**common),
        train_dataset=TinyDataset(),
        callbacks=[
            StopAfterStepsCallback(4),
            PersistentCheckpointCallback(persistent),
        ],
    )
    result = resumed.train(resume_from_checkpoint=str(saved))
    assert resumed.state.global_step == 4
    assert result.global_step == 4
    assert is_complete_checkpoint(persistent / "checkpoint-4")
