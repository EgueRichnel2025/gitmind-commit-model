# F7 — CodeT5-small model and tokenizer preparation

Candidate: Salesforce/codet5-small  
Pinned model revision: b1ee9570c289f21b5922b9c768a1ce12957bf968  
Dataset revision: 5fd076e67b812a9f3d1999e5e40f71715f84bb51

## Verified architecture

The pinned Hugging Face config reports:

| Property | Value |
|---|---:|
| model_type | t5 |
| Architecture | T5ForConditionalGeneration |
| Vocabulary size | 32,100 |
| d_model | 512 |
| d_ff | 2,048 |
| Encoder layers | 6 |
| Decoder layers | 6 |
| Attention heads | 8 |
| Configured positions | 512 |

The local fast tokenizer loads as RobertaTokenizerFast, has 32,100 tokens,
a maximum length of 512, and provides the expected CodeT5 special and
sentinel tokens.

## Input and target policy

- Source input: per-file diff token windows, maximum 512 tokens including
  special tokens.
- Chunk overlap: 32 tokens.
- Target: original commit message, maximum 128 tokens.
- Truncation: disabled; long diffs are chunked rather than silently cut.
- Padding: dynamic at batch collation time.
- Generation: three suggestions, five beams, maximum 128 new tokens.

Model config and tokenizer revision are pinned independently from the
CommitChronicle dataset revision. scripts/validate_model_assets.py checks
architecture, vocabulary, native length, special-token behavior and writes
SHA-256 checksums for local config/tokenizer files.

## Current machine status

- Tokenizer loads locally and a tokenization smoke test passes.
- Model config loads locally and reports the expected T5 architecture.
- The pytorch_model.bin checkpoint weights are not yet cached.
- PyTorch is not installed in the project environment.
- The local NVIDIA GeForce MX550 has 2 GB VRAM; full fine-tuning should be
  planned on a suitable cloud GPU after the data and license gates are clear.

## License and release status

Hugging Face model metadata labels the checkpoint Apache-2.0, but the
Salesforce upstream CodeT5 repository contains a BSD-3-Clause source-code
license and additional responsible-use language. The Hugging Face model card
says it was authored by Hugging Face because the original team did not supply
a model card. Artifact-level rights and notices therefore remain under
review. No model weights are being published or trained at this stage.

See docs/license_review.md and docs/dependency_license_inventory.md.

## Model-readiness gate

The model config and tokenizer have passed local compatibility validation,
but the checkpoint weights are not cached and PyTorch is not installed in
the project environment. The local MX550 has only 2 GB VRAM. F7 is therefore
complete for reproducible configuration/tokenizer preparation only; it is
not a loaded model or an environment ready for fine-tuning. Training remains
disabled pending the data rebuild, provenance/license review and a suitable
cloud GPU environment.
