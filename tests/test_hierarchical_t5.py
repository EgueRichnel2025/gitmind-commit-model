from functools import partial

import torch
from transformers import Seq2SeqTrainer, Seq2SeqTrainingArguments, T5Config

from gitmind_commit_model.training.hierarchical_t5 import (
    ChunkedT5ForConditionalGeneration,
    collate_commit_chunks,
)


def make_tiny_model() -> ChunkedT5ForConditionalGeneration:
    config = T5Config(
        vocab_size=64,
        d_model=32,
        d_kv=8,
        d_ff=64,
        num_layers=1,
        num_decoder_layers=1,
        num_heads=4,
        relative_attention_num_buckets=16,
        relative_attention_max_distance=32,
        pad_token_id=0,
        eos_token_id=1,
        decoder_start_token_id=0,
    )
    return ChunkedT5ForConditionalGeneration(config)


def test_collator_pads_chunk_count_tokens_and_one_label_per_commit() -> None:
    batch = collate_commit_chunks(
        [
            {"input_ids": [[5, 6, 1], [7, 1]], "labels": [8, 9, 1]},
            {"input_ids": [[10, 1]], "labels": [11, 1]},
        ],
        pad_token_id=0,
    )

    assert batch["input_ids"].shape == (2, 2, 3)
    assert batch["attention_mask"].shape == (2, 2, 3)
    assert batch["labels"].shape == (2, 3)
    assert batch["attention_mask"][0, 1].tolist() == [1, 1, 0]
    assert batch["attention_mask"][1, 1].tolist() == [0, 0, 0]
    assert batch["labels"][1].tolist() == [11, 1, -100]


def test_chunked_t5_forward_computes_one_loss_per_commit_and_backpropagates() -> None:
    model = make_tiny_model()
    batch = collate_commit_chunks(
        [
            {"input_ids": [[5, 6, 1], [7, 8, 1]], "labels": [9, 10, 1]},
            {"input_ids": [[11, 1]], "labels": [12, 1]},
        ],
        pad_token_id=0,
    )

    output = model(**batch)

    assert output.loss.ndim == 0
    assert torch.isfinite(output.loss)
    output.loss.backward()
    assert model.encoder.block[0].layer[0].SelfAttention.q.weight.grad is not None
    assert model.decoder.block[0].layer[1].EncDecAttention.q.weight.grad is not None


def test_chunked_t5_accepts_trainer_num_items_in_batch_and_backpropagates(
    tmp_path,
) -> None:
    model = make_tiny_model()
    batch = collate_commit_chunks(
        [
            {"input_ids": [[5, 6, 1], [7, 8, 1]], "labels": [9, 10, 1]},
            {"input_ids": [[11, 1]], "labels": [12, 1]},
        ],
        pad_token_id=0,
    )
    trainer = Seq2SeqTrainer(
        model=model,
        args=Seq2SeqTrainingArguments(
            output_dir=str(tmp_path),
            report_to="none",
            use_cpu=True,
            per_device_train_batch_size=2,
        ),
    )

    # Trainer must not infer support from **kwargs: this model does not use
    # num_items_in_batch to normalize T5's built-in mean token loss.
    assert trainer.model_accepts_loss_kwargs is False
    loss = trainer.compute_loss(
        model,
        batch,
        num_items_in_batch=torch.tensor(4),
    )

    assert loss.ndim == 0
    assert torch.isfinite(loss)
    loss.backward()
    assert model.encoder.block[0].layer[0].SelfAttention.q.weight.grad is not None
    assert model.decoder.block[0].layer[1].EncDecAttention.q.weight.grad is not None

    # Direct callers can still supply the Trainer kwarg without leaking it to T5.
    direct_output = model(**batch, num_items_in_batch=torch.tensor(4))
    assert torch.isfinite(direct_output.loss)


def test_chunked_t5_generates_one_sequence_per_commit() -> None:
    model = make_tiny_model().eval()
    batch = collate_commit_chunks(
        [
            {"input_ids": [[5, 6, 1], [7, 8, 1]], "labels": [9, 1]},
            {"input_ids": [[11, 1]], "labels": [12, 1]},
        ],
        pad_token_id=0,
    )
    generated = model.generate_from_chunks(
        batch["input_ids"],
        batch["attention_mask"],
        max_new_tokens=4,
        num_beams=2,
    )
    assert generated.ndim == 2
    assert generated.shape[0] == 2


def test_chunked_t5_keeps_standard_two_dimensional_input_support() -> None:
    model = make_tiny_model()
    output = model(
        input_ids=torch.tensor([[5, 6, 1]]),
        attention_mask=torch.tensor([[1, 1, 1]]),
        labels=torch.tensor([[7, 1]]),
    )
    assert torch.isfinite(output.loss)


def test_trainer_dataloader_preserves_labels_for_hierarchical_collator(tmp_path) -> None:
    """Trainer column pruning must retain labels required by the custom collator."""
    trainer = Seq2SeqTrainer(
        model=make_tiny_model(),
        args=Seq2SeqTrainingArguments(
            output_dir=str(tmp_path),
            report_to="none",
            use_cpu=True,
            per_device_train_batch_size=1,
            remove_unused_columns=True,
        ),
        train_dataset=[
            {"input_ids": [[5, 6, 1], [7, 1]], "labels": [8, 9, 1]},
            {"input_ids": [[10, 1]], "labels": [11, 1]},
        ],
        data_collator=partial(collate_commit_chunks, pad_token_id=0),
    )

    batch = next(iter(trainer.get_train_dataloader()))

    assert set(batch) == {"input_ids", "attention_mask", "labels"}
    assert batch["input_ids"].ndim == 3
    assert batch["labels"].ndim == 2
