"""Hierarchical multi-chunk T5 supervision at the commit level.

Each commit is one training example containing several independently encoded
diff chunks and one global commit-message target. Encoder self-attention stays
within chunks; the decoder cross-attends to the concatenated chunk states.
"""

from __future__ import annotations

from typing import Any

import torch
from transformers import T5ForConditionalGeneration
from transformers.modeling_outputs import BaseModelOutput


class ChunkedT5ForConditionalGeneration(T5ForConditionalGeneration):
    """T5 that encodes [batch, chunks, tokens] and predicts one target per commit."""

    # This model uses T5's mean token loss; it does not implement the custom
    # num_items_in_batch normalization expected by Trainer. Without this flag,
    # Trainer infers support from **kwargs, forwards that argument, and skips
    # its normal gradient-accumulation loss scaling.
    accepts_loss_kwargs = False

    def encode_chunks(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor | None = None,
    ) -> tuple[BaseModelOutput, torch.Tensor]:
        if input_ids.ndim != 3:
            raise ValueError("input_ids must have shape [batch, chunks, tokens].")
        batch_size, chunk_count, token_count = input_ids.shape
        if chunk_count < 1 or token_count < 1:
            raise ValueError("Each commit must contain at least one non-empty chunk.")

        if attention_mask is None:
            attention_mask = input_ids.ne(self.config.pad_token_id).long()
        if attention_mask.shape != input_ids.shape:
            raise ValueError("attention_mask must have the same shape as input_ids.")

        flat_ids = input_ids.reshape(batch_size * chunk_count, token_count)
        flat_mask = attention_mask.reshape(batch_size * chunk_count, token_count)
        encoded = self.encoder(
            input_ids=flat_ids,
            attention_mask=flat_mask,
            return_dict=True,
        )
        hidden_size = encoded.last_hidden_state.shape[-1]
        combined_hidden = encoded.last_hidden_state.reshape(
            batch_size, chunk_count * token_count, hidden_size
        )
        combined_mask = flat_mask.reshape(batch_size, chunk_count * token_count)
        return BaseModelOutput(last_hidden_state=combined_hidden), combined_mask

    def forward(
        self,
        input_ids: torch.Tensor | None = None,
        attention_mask: torch.Tensor | None = None,
        labels: torch.Tensor | None = None,
        encoder_outputs: BaseModelOutput | None = None,
        num_items_in_batch: torch.Tensor | int | None = None,
        **kwargs: Any,
    ):
        # Transformers Trainer 4.57.x may pass this training-only argument to
        # models whose forward signature accepts **kwargs. T5's forward method
        # does not support it, so consume it here instead of forwarding it.
        del num_items_in_batch

        if input_ids is not None and input_ids.ndim == 3:
            encoder_outputs, attention_mask = self.encode_chunks(input_ids, attention_mask)
            input_ids = None
        return super().forward(
            input_ids=input_ids,
            attention_mask=attention_mask,
            labels=labels,
            encoder_outputs=encoder_outputs,
            **kwargs,
        )

    @torch.no_grad()
    def generate_from_chunks(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor | None = None,
        **generation_kwargs: Any,
    ) -> torch.Tensor:
        """Generate one message from all chunks belonging to each commit."""
        encoder_outputs, combined_mask = self.encode_chunks(input_ids, attention_mask)
        return super().generate(
            encoder_outputs=encoder_outputs,
            attention_mask=combined_mask,
            **generation_kwargs,
        )


def collate_commit_chunks(
    features: list[dict[str, Any]],
    *,
    pad_token_id: int,
    label_pad_token_id: int = -100,
    pad_to_multiple_of: int | None = None,
) -> dict[str, torch.Tensor]:
    """Pad variable numbers/lengths of chunks while keeping one label per commit."""
    if not features:
        raise ValueError("Cannot collate an empty batch.")

    chunk_lists = [feature["input_ids"] for feature in features]
    label_lists = [feature["labels"] for feature in features]
    if any(not chunks for chunks in chunk_lists):
        raise ValueError("Every commit must contain at least one chunk.")
    if any(not labels for labels in label_lists):
        raise ValueError("Every commit must contain a non-empty target.")

    max_chunks = max(len(chunks) for chunks in chunk_lists)
    max_tokens = max(len(chunk) for chunks in chunk_lists for chunk in chunks)
    if pad_to_multiple_of:
        if pad_to_multiple_of < 1:
            raise ValueError("pad_to_multiple_of must be positive.")
        max_tokens = (
            (max_tokens + pad_to_multiple_of - 1) // pad_to_multiple_of
        ) * pad_to_multiple_of
    max_labels = max(len(labels) for labels in label_lists)

    batch_ids = torch.full(
        (len(features), max_chunks, max_tokens), pad_token_id, dtype=torch.long
    )
    batch_mask = torch.zeros_like(batch_ids)
    batch_labels = torch.full(
        (len(features), max_labels), label_pad_token_id, dtype=torch.long
    )

    for batch_index, (chunks, labels) in enumerate(zip(chunk_lists, label_lists, strict=True)):
        for chunk_index, chunk in enumerate(chunks):
            if not chunk:
                raise ValueError("Empty chunks are not allowed.")
            length = len(chunk)
            batch_ids[batch_index, chunk_index, :length] = torch.tensor(
                chunk, dtype=torch.long
            )
            batch_mask[batch_index, chunk_index, :length] = 1
        batch_labels[batch_index, : len(labels)] = torch.tensor(
            labels, dtype=torch.long
        )

    return {
        "input_ids": batch_ids,
        "attention_mask": batch_mask,
        "labels": batch_labels,
    }
