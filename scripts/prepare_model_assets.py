"""Download and verify the pinned CodeT5-small weights and tokenizer."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from huggingface_hub import snapshot_download
from transformers import AutoConfig, AutoModelForSeq2SeqLM, AutoTokenizer


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-id", default="Salesforce/codet5-small")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=Path("artifacts/model_assets.json"))
    parser.add_argument("--local-files-only", action="store_true")
    args = parser.parse_args()

    snapshot = Path(
        snapshot_download(
            repo_id=args.model_id,
            revision=args.revision,
            cache_dir=str(args.cache_dir),
            local_files_only=args.local_files_only,
        )
    )
    config = AutoConfig.from_pretrained(snapshot, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(snapshot, use_fast=True, local_files_only=True)
    model = AutoModelForSeq2SeqLM.from_pretrained(snapshot, local_files_only=True)
    if config.model_type != "t5" or len(tokenizer) != config.vocab_size:
        raise SystemExit("Model/tokenizer architecture or vocabulary mismatch.")
    if model.get_input_embeddings().weight.shape[0] != len(tokenizer):
        raise SystemExit("Loaded embedding matrix does not match tokenizer vocabulary.")
    probe = "fix(core): handle empty input"
    ids = tokenizer(probe, return_tensors="pt")
    generated = model.generate(**ids, max_new_tokens=12, num_beams=1)
    decoded = tokenizer.decode(generated[0], skip_special_tokens=True)
    files = sorted(p for p in snapshot.iterdir() if p.is_file())
    report = {
        "model_id": args.model_id,
        "revision": args.revision,
        "snapshot": str(snapshot),
        "model_type": config.model_type,
        "architecture": config.architectures,
        "vocab_size": len(tokenizer),
        "parameters": sum(p.numel() for p in model.parameters()),
        "files": {p.name: {"bytes": p.stat().st_size, "sha256": sha256(p)} for p in files},
        "generation_smoke_test": {"input": probe, "output_non_empty": bool(decoded.strip())},
        "validated_at_utc": datetime.now(UTC).isoformat(),
    }
    if not decoded.strip():
        raise SystemExit("Generation smoke test returned empty output.")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
