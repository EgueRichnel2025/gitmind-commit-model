"""Validate the pinned CodeT5 configuration and tokenizer without loading weights."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from importlib.util import find_spec
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_model_tokenizer(
    config: Any,
    tokenizer: Any,
    *,
    model_revision: str,
    expected_source_length: int,
    expected_target_length: int,
    expected_vocab_size: int,
) -> dict[str, Any]:
    """Assert architecture/tokenizer compatibility and return safe metadata."""
    if config.model_type != "t5":
        raise ValueError(f"Expected T5 model_type, got {config.model_type!r}.")
    if "T5ForConditionalGeneration" not in (config.architectures or []):
        raise ValueError("Checkpoint architecture is not T5ForConditionalGeneration.")
    if tokenizer.__class__.__name__ != "RobertaTokenizerFast":
        raise ValueError(f"Unexpected tokenizer class: {tokenizer.__class__.__name__}.")
    if len(tokenizer) != expected_vocab_size:
        raise ValueError(
            f"Tokenizer vocab mismatch: expected {expected_vocab_size}, got {len(tokenizer)}."
        )
    if config.vocab_size != len(tokenizer):
        raise ValueError(
            f"Model/tokenizer vocab mismatch: {config.vocab_size} != {len(tokenizer)}."
        )
    if getattr(config, "n_positions", None) is None:
        raise ValueError("Checkpoint config does not expose n_positions.")
    if expected_source_length > config.n_positions:
        raise ValueError(
            f"Source length {expected_source_length} exceeds model limit {config.n_positions}."
        )
    if expected_target_length > config.n_positions:
        raise ValueError(
            f"Target length {expected_target_length} exceeds model limit {config.n_positions}."
        )
    if expected_source_length != tokenizer.model_max_length:
        raise ValueError("Configured source length must match tokenizer.model_max_length.")

    probe = "fix(core): handle empty input"
    token_ids = tokenizer.encode(probe, add_special_tokens=True)
    decoded = tokenizer.decode(token_ids, skip_special_tokens=True)
    if not token_ids or len(token_ids) > expected_source_length:
        raise ValueError("Tokenizer smoke test produced invalid token IDs.")
    if not decoded.strip():
        raise ValueError("Tokenizer smoke test decoded to an empty string.")

    return {
        "model_revision": model_revision,
        "model_type": config.model_type,
        "architectures": list(config.architectures or []),
        "vocab_size": int(config.vocab_size),
        "d_model": int(config.d_model),
        "d_ff": int(config.d_ff),
        "encoder_layers": int(config.num_layers),
        "decoder_layers": int(config.num_decoder_layers),
        "attention_heads": int(config.num_heads),
        "native_positions": int(config.n_positions),
        "tokenizer_class": tokenizer.__class__.__name__,
        "tokenizer_vocab_size": len(tokenizer),
        "tokenizer_max_length": int(tokenizer.model_max_length),
        "source_max_length": expected_source_length,
        "target_max_length": expected_target_length,
        "special_tokens": tokenizer.special_tokens_map,
        "smoke_test": {
            "input": probe,
            "token_count": len(token_ids),
            "decoded_non_empty": bool(decoded.strip()),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-id", default="Salesforce/codet5-small")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--source-length", type=int, default=512)
    parser.add_argument("--target-length", type=int, default=128)
    parser.add_argument("--vocab-size", type=int, default=32100)
    parser.add_argument("--local-files-only", action="store_true")
    args = parser.parse_args()

    from transformers import AutoConfig, AutoTokenizer

    config = AutoConfig.from_pretrained(
        args.model_id,
        revision=args.revision,
        cache_dir=str(args.cache_dir) if args.cache_dir else None,
        local_files_only=args.local_files_only,
    )
    tokenizer = AutoTokenizer.from_pretrained(
        args.model_id,
        revision=args.revision,
        cache_dir=str(args.cache_dir) if args.cache_dir else None,
        use_fast=True,
        local_files_only=args.local_files_only,
    )
    result = validate_model_tokenizer(
        config,
        tokenizer,
        model_revision=args.revision,
        expected_source_length=args.source_length,
        expected_target_length=args.target_length,
        expected_vocab_size=args.vocab_size,
    )

    snapshot = (
        (
            Path(args.cache_dir).expanduser().resolve()
            if args.cache_dir
            else Path.home() / ".cache/huggingface/hub"
        )
        / "models--Salesforce--codet5-small"
        / "snapshots"
        / args.revision
    )
    file_checksums: dict[str, str] = {}
    for filename in (
        "config.json",
        "tokenizer_config.json",
        "vocab.json",
        "merges.txt",
        "added_tokens.json",
        "special_tokens_map.json",
    ):
        file_path = snapshot / filename
        if file_path.is_file():
            file_checksums[filename] = sha256_file(file_path)
    weights_path = snapshot / "pytorch_model.bin"
    result["cached_artifacts"] = {
        "checksums_sha256": file_checksums,
        "weights_present": weights_path.is_file(),
        "weights_sha256": (sha256_file(weights_path) if weights_path.is_file() else None),
        "pytorch_installed": find_spec("torch") is not None,
    }
    result["validated_at_utc"] = datetime.now(UTC).isoformat()
    result["training_authorized"] = False

    report_path = args.report.expanduser().resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
