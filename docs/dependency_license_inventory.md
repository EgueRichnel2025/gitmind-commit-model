# Direct dependency license inventory

**Status:** preliminary inventory of direct dependencies installed in the
project's Linux environment on 2026-11-27. This is not a complete SBOM,
legal clearance or audit of all transitive dependencies.

## Runtime and experiment dependencies

| Package | Installed version | Metadata license | Notes |
|---|---:|---|---|
| PyYAML | 6.0.4 | MIT | Runtime dependency |
| datasets | 5.0.1 | Apache-2.0 | Experiment extra |
| pyarrow | 26.0.1 | Apache-2.0 | Experiment extra |
| huggingface-hub | 0.36.2 | Apache-2.0 | Experiment extra |
| transformers | 4.57.6 | Apache-2.0 | Experiment extra |
| tokenizers | 0.22.2 | Apache-2.0 | Experiment extra |
| sentencepiece | 0.2.3 | Apache-2.0 | Experiment extra |

## Development dependencies

| Package | Installed version | Metadata license |
|---|---:|---|
| pytest | 9.2.0 | MIT |
| ruff | 0.17.6 | MIT |

## Not installed

- PyTorch (torch) was not installed in this environment at the time of
  inspection. No version or license is claimed for it.

## Scope and caveats

- Versions above are the installed environment versions, not a lockfile.
  They can differ from unconstrained versions resolved on another machine.
- License values come from installed distribution metadata and classifiers.
  They must be confirmed against the exact package release license files
  before a formal distribution.
- This inventory covers direct requirements only. It is not a transitive
  dependency/SBOM inventory.
- Optional package extras may install additional packages with separate
  licenses and notices.
- This table does not cover the CodeT5 checkpoint or tokenizer assets,
  CommitChronicle, or any repository code used for training.
- Before publishing a release, generate an SBOM from the locked environment,
  review every transitive package, and retain required notices.

## Reproducible follow-up

After introducing a committed lockfile, regenerate the inventory from that
lock and compare it with this preliminary metadata snapshot.
