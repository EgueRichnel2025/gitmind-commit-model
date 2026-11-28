# GitMind Commit Model

A machine learning project dedicated to generating meaningful Git commit
messages from code diffs.

## Objective

Develop and fine-tune a specialized AI model capable of understanding
code modifications and generating relevant commit messages.

## Technical approach

- Task: Conditional text generation.
- Learning paradigm: Supervised learning.
- Architecture: Transformer Encoder-Decoder.
- Initial model candidate: Salesforce CodeT5-small.
- Framework: PyTorch and Hugging Face Transformers.
- Training environment: Google Colab.
- Inference: Local execution through GitMind CLI.

## Machine Learning Pipeline

1. Collect commit datasets.
2. Clean and analyze the data.
3. Prepare training, validation and test datasets.
4. Load a pretrained model.
5. Fine-tune the model.
6. Evaluate its performance.
7. Export the trained model.
8. Integrate it into GitMind.

## Repository Structure

- configs/: model and training configurations.
- data/: datasets.
- notebooks/: experiments and Colab notebooks.
- scripts/: data preparation scripts.
- src/: Python source code.
- tests/: automated tests.
- docs/: technical documentation.
- artifacts/: generated model artifacts.

## Data Governance

External datasets must be checked for their licenses and usage conditions.
The original GitMind Commit Model source code is licensed under Apache-2.0.
That license does not cover external datasets, base checkpoints or model weights.
CommitChronicle declares 'other' and requires compliance with each source
repository's original license; this project does not redistribute its
corpus. See docs/license_review.md.
Private source code, credentials and sensitive information must never be
included without authorization.

## Project Status

The project is in the data-quality and preprocessing phase. A resumable
Parquet pipeline and conservative file-section filtering policy are
implemented and tested. The source corpus has known validation/test leakage
and its license/provenance review is still pending, so model training is
intentionally blocked. See [the master backlog](docs/MASTER_BACKLOG.md),
[dataset audit](docs/dataset_audit.md) and
[preprocessing quality policy](docs/preprocessing_quality_policy.md).

## F4–F7 status

The current preprocessing, data-audit, split-repair and CodeT5 preparation
checkpoint is documented in [docs/f4_f7_status.md](docs/f4_f7_status.md).
The original data remains read-only, and training is not authorized.

## Training pipeline

A resumable Seq2Seq fine-tuning runner is available in
`scripts/train_model.py`. It consumes pre-tokenized Parquet shards using
Arrow memory mapping, uses train and validation only, saves checkpoints and
can resume from a checkpoint. See [training readiness](docs/TRAINING_READINESS.md)
for the synthetic smoke test, local CPU profile and cloud GPU profile.
The full experiment is not started automatically.
