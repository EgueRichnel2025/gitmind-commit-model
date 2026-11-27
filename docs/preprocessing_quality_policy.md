# Preprocessing quality policy

**Policy version:** `f4-file-filtering-v2`  
**Status:** implemented in the preprocessing code; full corpus rebuild not yet run.

## Purpose

The pipeline must retain informative source changes while reducing repeated
machine-generated, binary, and environment-specific content. Filtering is
performed at file-section level, not by blindly rejecting an entire commit.

## Processing order

1. Validate the commit identity and construct the normalized record.
2. Scan the complete record for sensitive-content patterns.
3. Classify individual file sections using the path and decoded diff marker.
4. Remove only sections that match an explicit low-signal rule.
5. Preserve substantive sections and the original commit target.
6. Reject a commit only when no file section remains.
7. Count removed file sections by category and persist those counts in the
   dataset build registry and manifest.

Secret scanning deliberately occurs before filtering so that removing a
lockfile or generated artifact cannot hide a sensitive value from the scan.

## Current exclusions

- Dependency lockfiles: npm, Yarn, pnpm, Bun, Cargo, Poetry, Pipenv, PDM,
  uv, Composer, Bundler, Go checksum, Gradle, CocoaPods, Dart, Mix and Paket.
- Operating-system metadata: `.DS_Store`, AppleDouble files, `Thumbs.db`,
  `desktop.ini` and related metadata.
- Clearly identified IDE metadata: selected IntelliJ project metadata and
  VS Code Rope project state.
- Binary files: known binary extensions, plus diffs explicitly marked
  `Binary files differ` or `GIT binary patch`.
- Generated artifacts: common minified, source-map and generated protobuf
  suffixes.
- Generated/vendor directories: configured dependency, build, distribution,
  cache and vendor directories.

The path rules are heuristics. Their impact must be measured on a sample
before a full rebuild is considered final.

## Preservation rules

- A commit containing both noise and source code keeps the source-code
  sections; it is not rejected merely because one file is excluded.
- A rename is retained when at least one side identifies a substantive file.
- CI workflow files and other project configuration are retained.
- `LICENSE` and `NOTICE` files are retained; their contents may be useful
  for governance and are not treated as generic noise.
- Ordinary project settings such as `.vscode/settings.json` are retained.
- The commit message target remains unchanged for retained sections.

## Auditability

Each build fingerprint includes the policy metadata and policy version.
Removed section counts are stored using internal prefixed counters and
published separately as `filtered_file_sections` in each split manifest.
These counts must not be mixed with commit-level rejection counts.

## Safety gates

- The original source corpus is read-only and must never be overwritten.
- Rebuilt data must use a new, versioned output directory.
- Training remains disabled until the dataset license and provenance review
  is completed.
- The new dataset cannot be called evaluation-safe until exact and
  near-duplicate leakage has been checked across all three partitions.
- No model weights may be published before the base checkpoint, tokenizer,
  source code, dataset terms and resulting weights have been reviewed.

## Known limitations and next review

- The current path rules are conservative heuristics, not semantic analysis.
- A text extension does not guarantee that a decoded diff is meaningful.
- A retained mixed commit can still have a target message that partly refers
  to a filtered file; this is a known weak-supervision limitation.
- Full three-way duplicate and near-duplicate analysis is still required.
- Review false positives and false negatives on stratified samples before
  accepting the rebuilt corpus.

## Personal-data and credential handling (v2)

Credential-like values are scanned across the complete commit before any
file section is excluded. Detected GitHub/GitLab, AWS, Google, Slack, Stripe,
npm/PyPI tokens, bearer credentials and private keys reject the complete
commit; matched values are never written into logs or counters.

Email addresses and globally routable IPv4 addresses are treated as potential
personal data. The corresponding filter counters use the categories email
and public_ipv4. When found in a file path/diff, only that file section is
excluded and other substantive sections remain. When found in the target
commit message, the commit is rejected because changing the target would
alter the training label. Private, loopback, link-local, reserved and
documentation-range IPv4 literals (for example 127.0.0.1 and 192.0.2.10) are
not classified as public personal IP addresses.

The detector is heuristic. It requires a stratified false-positive and
false-negative review; it is not a guarantee that all credentials or personal
data are detected.
