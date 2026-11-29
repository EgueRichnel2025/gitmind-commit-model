"""Verified, interruption-safe synchronization of Trainer checkpoints."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from transformers import TrainerCallback

_MARKER = "_GITMIND_COMPLETE.json"


def _inventory(root: Path) -> dict[str, dict[str, Any]]:
    files: dict[str, dict[str, Any]] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.name != _MARKER):
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        files[path.relative_to(root).as_posix()] = {
            "size": path.stat().st_size,
            "sha256": digest.hexdigest(),
        }
    return files


def is_complete_checkpoint(path: Path) -> bool:
    """Return true only when marker inventory still matches every file."""
    path = Path(path)
    marker = path / _MARKER
    if not path.is_dir() or not marker.is_file():
        return False
    try:
        payload = json.loads(marker.read_text(encoding="utf-8"))
        return payload.get("files") == _inventory(path)
    except (OSError, ValueError, TypeError):
        return False


def require_complete_checkpoint(path: Path) -> Path:
    """Reject missing, interrupted, or corrupted persistent checkpoints."""
    path = Path(path)
    if not (path / _MARKER).is_file():
        raise RuntimeError(f"Persistent checkpoint has no completion marker: {path}")
    if not is_complete_checkpoint(path):
        raise RuntimeError(f"Persistent checkpoint failed integrity verification: {path}")
    return path


def sync_checkpoint(source: Path, destination_root: Path, *, keep: int = 2) -> Path:
    """Copy a fully written local checkpoint, verify it, then publish atomically."""
    source = Path(source)
    destination_root = Path(destination_root)
    if not source.is_dir() or not source.name.startswith("checkpoint-"):
        raise ValueError(f"Not a Trainer checkpoint directory: {source}")
    if keep < 1:
        raise ValueError("keep must be at least one")

    source_inventory = _inventory(source)
    required = {"trainer_state.json", "optimizer.pt", "scheduler.pt", "rng_state.pth"}
    missing = required - source_inventory.keys()
    if not ({"model.safetensors", "pytorch_model.bin"} & source_inventory.keys()):
        missing.add("model.safetensors or pytorch_model.bin")
    if missing:
        raise RuntimeError(f"Checkpoint is not fully written; missing: {sorted(missing)}")

    destination_root.mkdir(parents=True, exist_ok=True)
    final = destination_root / source.name
    if is_complete_checkpoint(final):
        return final

    staging = destination_root / f".{source.name}.uploading"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(source, staging)
    copied_inventory = _inventory(staging)
    if copied_inventory != source_inventory:
        shutil.rmtree(staging, ignore_errors=True)
        raise OSError(f"Checkpoint verification failed after copying {source.name}")

    marker_payload = {
        "schema_version": 1,
        "checkpoint": source.name,
        "files": copied_inventory,
    }
    marker_tmp = staging / f"{_MARKER}.tmp"
    marker_tmp.write_text(json.dumps(marker_payload, indent=2) + "\n", encoding="utf-8")
    os.replace(marker_tmp, staging / _MARKER)
    if final.exists():
        shutil.rmtree(final)
    os.replace(staging, final)
    if not is_complete_checkpoint(final):
        raise OSError(f"Published checkpoint failed final verification: {final}")

    # Keep the newest complete checkpoints; never delete the just-published one.
    complete = [p for p in destination_root.glob("checkpoint-*") if is_complete_checkpoint(p)]
    complete.sort(key=lambda p: int(p.name.rsplit("-", 1)[-1]))
    for old in complete[:-keep]:
        if old != final:
            shutil.rmtree(old)
    return final


class PersistentCheckpointCallback(TrainerCallback):
    """Sync each completed Trainer save to persistent storage."""

    def __init__(self, destination: Path, *, keep: int = 2):
        self.destination = Path(destination)
        self.keep = keep

    def on_save(self, args, state, control, **kwargs):
        source = Path(args.output_dir) / f"checkpoint-{state.global_step}"
        published = sync_checkpoint(source, self.destination, keep=self.keep)
        print(
            f"[GitMind] Checkpoint {state.global_step} vérifié sur stockage persistant : "
            f"{published}"
        )
        return control
