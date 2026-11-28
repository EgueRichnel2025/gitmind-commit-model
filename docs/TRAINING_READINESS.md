# Training readiness — GitMind Commit Model

## Prepared components

- Seq2Seq fine-tuning runner reading pre-tokenized Parquet with Arrow memory mapping.
- Dynamic padding, ignored label padding, deterministic seeds, evaluation, best-checkpoint selection, safetensors and resume support.
- CPU fallback for low-VRAM devices and CUDA mixed precision/gradient checkpointing for suitable GPUs.
- Synthetic isolated CPU smoke test; it does not consume the research corpus.
- Local CPU and cloud GPU resource profiles.

## Synthetic smoke test

After installing the training dependencies and caching the pinned model:

    python scripts/smoke_train.py --revision b1ee9570c289f21b5922b9c768a1ce12957bf968 --cache-dir /path/to/hf-cache

## Real experiment (not launched)

    python scripts/train_model.py --dataset-dir /path/to/approved-dataset --revision b1ee9570c289f21b5922b9c768a1ce12957bf968 --cache-dir /path/to/hf-cache --output-dir artifacts/runs/codet5-small

Resume with --resume-from-checkpoint PATH. The test split is never loaded by the training runner.

## Hardware

The local MX550 has 2 GB VRAM; use the CPU profile locally. Full fine-tuning of the complete corpus is intended for a cloud GPU with at least 16 GB VRAM (24 GB preferred). The Parquet data is memory-mapped; it is not copied wholesale into RAM.

## Data format

Each Parquet row must contain input_ids and labels as integer sequences. Train and validation directories must contain verified Parquet shards. Validate the manifest and audit the exact dataset path before any real experiment.

## Governance

Technical smoke tests use synthetic data. Source dataset provenance, source repository licenses and model checkpoint terms remain separate release-review items. No public redistribution rights are inferred from this training code.

## Download and validate the exact base checkpoint

    python scripts/prepare_model_assets.py --revision b1ee9570c289f21b5922b9c768a1ce12957bf968 --cache-dir /path/to/hf-cache

This downloads the pinned snapshot, loads the full weights, checks the
tokenizer/embedding dimensions and performs a short generation smoke test.
It writes a local SHA-256 inventory. It does not fine-tune the model.
