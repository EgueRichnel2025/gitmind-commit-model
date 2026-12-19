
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

    for path in sorted(
        p for p in root.rglob("*")
        if p.is_file() and p.name != _MARKER
    ):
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
    path = Path(path)

    if not (path / _MARKER).is_file():
        raise RuntimeError(
            f"Persistent checkpoint has no completion marker: {path}"
        )

    if not is_complete_checkpoint(path):
        raise RuntimeError(
            f"Persistent checkpoint failed integrity verification: {path}"
        )

    return path


def sync_checkpoint(
    source: Path,
    destination_root: Path,
    *,
    keep: int = 2,
    world_size: int = 1,
    require_scaler: bool = False,
) -> Path:

    source = Path(source)
    destination_root = Path(destination_root)

    if not source.is_dir() or not source.name.startswith("checkpoint-"):
        raise ValueError(f"Not a Trainer checkpoint directory: {source}")

    if keep < 1 or world_size < 1:
        raise ValueError("keep and world_size must be positive.")

    source_inventory = _inventory(source)

    required = {
        "trainer_state.json",
        "optimizer.pt",
        "scheduler.pt",
    }

    if require_scaler:
        required.add("scaler.pt")

    missing = required - source_inventory.keys()

    if not ({"model.safetensors", "pytorch_model.bin"} & source_inventory.keys()):
        missing.add("model.safetensors or pytorch_model.bin")

    # Transformers crée un fichier RNG distinct par processus DDP.
    if world_size == 1:
        expected_rng = {"rng_state.pth"}
    else:
        expected_rng = {
            f"rng_state_{rank}.pth"
            for rank in range(world_size)
        }

    missing_rng = expected_rng - source_inventory.keys()

    if "trainer_state.json" in missing:
        raise RuntimeError(
            f"Checkpoint {source} is not fully written: "
            "trainer_state.json is missing"
        )

    if missing:
        raise RuntimeError(
            f"Checkpoint incomplet : {sorted(missing)}"
        )

    if missing_rng:
        raise RuntimeError(
            f"États RNG DDP manquants : {sorted(missing_rng)}"
        )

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
        raise OSError(
            f"Vérification échouée après copie de {source.name}"
        )

    marker_payload = {
        "schema_version": 2,
        "checkpoint": source.name,
        "world_size": world_size,
        "files": copied_inventory,
    }

    marker_tmp = staging / f"{_MARKER}.tmp"

    marker_tmp.write_text(
        json.dumps(marker_payload, indent=2) + "\n",
        encoding="utf-8",
    )

    os.replace(marker_tmp, staging / _MARKER)

    # Préserver une ancienne version en cas d'échec.
    backup = destination_root / f".{source.name}.previous"

    if backup.exists():
        shutil.rmtree(backup)

    if final.exists():
        os.replace(final, backup)

    try:
        os.replace(staging, final)
    except Exception:
        if backup.exists() and not final.exists():
            os.replace(backup, final)
        raise
    else:
        if backup.exists():
            shutil.rmtree(backup)

    if not is_complete_checkpoint(final):
        raise OSError(
            f"Vérification finale échouée : {final}"
        )

    # Garder les checkpoints complets les plus récents.
    complete = [
        p for p in destination_root.glob("checkpoint-*")
        if is_complete_checkpoint(p)
    ]

    complete.sort(
        key=lambda p: int(p.name.rsplit("-", 1)[-1])
    )

    for old in complete[:-keep]:
        if old != final:
            shutil.rmtree(old)

    return final


class StopAfterStepsCallback(TrainerCallback):
    """End a training segment at an absolute optimizer step, saving it safely."""

    def __init__(self, stop_after_steps: int):
        if not isinstance(stop_after_steps, int) or stop_after_steps < 1:
            raise ValueError("stop_after_steps must be a positive integer")
        self.stop_after_steps = stop_after_steps

    def on_step_end(self, args, state, control, **kwargs):
        if state.global_step >= self.stop_after_steps:
            # Force a complete checkpoint even when the stop step is not on
            # the regular save cadence.
            control.should_save = True
            control.should_training_stop = True
        return control


class PersistentCheckpointCallback(TrainerCallback):

    def __init__(self, destination: Path, *, keep: int = 2):
        self.destination = Path(destination)
        self.keep = keep

    def on_save(self, args, state, control, **kwargs):
        import torch.distributed as dist

        world_size = int(getattr(args, "world_size", 1))
        process_index = int(getattr(args, "process_index", 0))

        distributed = (
            world_size > 1
            and dist.is_available()
            and dist.is_initialized()
        )

        # Attendre les fichiers RNG de tous les processus.
        if distributed:
            dist.barrier()

        error_message = None

        # Seul le processus principal copie les fichiers.
        if process_index == 0:
            try:
                source = (
                    Path(args.output_dir)
                    / f"checkpoint-{state.global_step}"
                )

                published = sync_checkpoint(
                    source,
                    self.destination,
                    keep=self.keep,
                    world_size=world_size,
                    require_scaler=bool(
                        getattr(args, "fp16", False)
                        or getattr(args, "bf16", False)
                    ),
                )

                print(
                    f"[GitMind] Checkpoint {state.global_step} "
                    f"vérifié sur stockage persistant : {published}",
                    flush=True,
                )

            except Exception as exc:
                error_message = (
                    f"{type(exc).__name__}: {exc}"
                )

        # Communiquer le résultat de la copie à tous les processus.
        if distributed:
            payload = [error_message]

            backend = str(dist.get_backend())
            collective_device = (
                args.device
                if "nccl" in backend.lower()
                else torch.device("cpu")
            )

            dist.broadcast_object_list(
                payload,
                src=0,
                device=collective_device,
            )

            error_message = payload[0]

        if error_message is not None:
            raise RuntimeError(
                f"Synchronisation persistante échouée : {error_message}"
            )

        return control
