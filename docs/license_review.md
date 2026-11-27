# License and provenance review

**Status: NOT CLEARED — training and artifact redistribution remain blocked.**

This document records a preliminary source review, not legal advice or a
formal legal opinion. It distinguishes the dataset container, the original
source repositories, the base checkpoint, and this project's own code.

## 1. CommitChronicle source dataset

Source: JetBrains-Research/commit-chronicle on Hugging Face.

- The Hugging Face dataset page declares its license as "other", not MIT,
  Apache-2.0, or another single permissive license.
- The dataset card describes a collection built from repositories selected
  for permissive licenses (Apache, BSD-3-Clause and MIT), but explicitly
  requires users to comply with the original licenses and attribution terms.
- The dataset card states that it aggregates commits from repositories with
  various licenses and that any use of the collected code must follow the
  original licenses, including attribution clauses where relevant.
- The dataset provides repository provenance and a license field for each
  example. This metadata is useful evidence, but it does not itself prove
  that every source file, commit, or repository was correctly classified.
- The card also instructs researchers to use only public, non-personal
  information where personal information is present, and not to use such
  information for spam or sale.

**Decision:** do not redistribute the raw or processed corpus as though it
were covered by one permissive dataset license. Do not publish trained
weights until source-license compatibility, attribution obligations,
personal-data handling, and the intended use have been reviewed.

## 2. Repository-level source code

The preprocessing policy currently accepts these metadata labels:

- MIT License
- Apache License 2.0
- BSD 3-Clause New or Revised License

This is only a first-pass filter. Before training or releasing artifacts:

- verify that the metadata corresponds to the repository revision from which
  the commit was collected;
- inspect missing, conflicting, dual, custom, and changed licenses;
- check vendored dependencies and file-level copyright or license notices;
- preserve source repository, commit hash, paths, and license provenance;
- establish the required attribution and notice mechanism;
- exclude repositories for which rights or provenance cannot be established.

A repository-level label must not be treated as proof that every file in
every historical commit is under that license.

## 3. CodeT5-small base checkpoint and tokenizer

Candidate: Salesforce/codet5-small.

- The Hugging Face model page identifies the checkpoint with
  apache-2.0 metadata. The model card also states that it was written by
  Hugging Face because the original releasing team did not provide a card.
- The upstream Salesforce CodeT5 repository describes its source code as
  BSD-3-Clause and includes additional responsible-use language in its
  README. The repository was archived on 2026-06-25 and is read-only.
- These are different artifacts and must not be conflated: the model
  checkpoint/tokenizer files, the upstream implementation, and the
  downstream training dataset need separate notices and provenance checks.
- Pin the exact model revision and retain the relevant model card and license
  text with the experiment record before downloading or distributing it.

**Preliminary status:** the Hugging Face checkpoint metadata declares
Apache-2.0, while the upstream source code has a BSD-3-Clause license and
additional responsible-use language. Because the upstream model release
did not author the Hugging Face model card, written artifact-level
clarification and a pinned revision review remain open. This does not clear
the training data or the resulting fine-tuned weights.

## 4. GitMind Commit Model source code

The original source code and documentation in this repository are now
declared under Apache License 2.0. The LICENSE and NOTICE files are
included, and pyproject.toml declares the license file. This choice
applies only to this project's original code and documentation.

Remaining checks before a public release:

- verify that every bundled dependency and copied snippet is compatible;
- document the separate terms of the dataset and base checkpoint;
- do not imply that a source-code license grants rights to the corpus or
  model weights.

## 5. Release gates

| Artifact / activity | Current decision |
| --- | --- |
| Publish preprocessing and audit source code | Possible after this repository's own license is selected and checked |
| Publish dataset manifests and aggregate statistics | Possible after privacy and provenance review |
| Redistribute raw or processed CommitChronicle examples | Blocked |
| Train on the corpus | Blocked pending legal/provenance review |
| Publish fine-tuned weights | Blocked pending legal review of training data and checkpoint terms |
| Publish evaluation code and synthetic fixtures | Possible after repository license review |

## 6. Official references checked on 2026-11-27

- CommitChronicle dataset card:
  https://huggingface.co/datasets/JetBrains-Research/commit-chronicle
- CodeT5-small model card (Apache-2.0 metadata):
  https://huggingface.co/Salesforce/codet5-small
- Salesforce CodeT5 upstream repository (BSD-3-Clause source; archived
  2026-06-25; README contains additional responsible-use language):
  https://github.com/salesforce/CodeT5
- Salesforce CodeT5 upstream BSD-3-Clause license text:
  https://github.com/salesforce/CodeT5/blob/main/LICENSE.txt

This is a preliminary documentation checkpoint. It is not a substitute for
review by a qualified legal professional before public model or dataset
release.

## 7. Direct dependency inventory

A preliminary installed-package metadata inventory is recorded in
docs/dependency_license_inventory.md. The currently installed direct
project/experiment dependencies report MIT or Apache-2.0 metadata. This is
not a complete transitive SBOM, and the project does not yet commit a fully
pinned environment lock. A formal release still requires release-specific
license verification and generated SBOM/notice review.
