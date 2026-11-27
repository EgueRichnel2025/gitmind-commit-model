"""Conservative file-level filtering for low-signal commit changes.

The policy removes generated dependency metadata and obvious binary or
machine-specific files while preserving substantive files from mixed commits.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from gitmind_commit_model.data.records import CommitRecord, FileSection

LOCKFILE_NAMES = frozenset(
    {
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "bun.lock",
        "bun.lockb",
        "cargo.lock",
        "poetry.lock",
        "pipfile.lock",
        "pdm.lock",
        "uv.lock",
        "composer.lock",
        "gemfile.lock",
        "go.sum",
        "gradle.lockfile",
        "podfile.lock",
        "pubspec.lock",
        "mix.lock",
        "paket.lock",
        "packages.lock.json",
    }
)

OS_METADATA_NAMES = frozenset({".ds_store", "thumbs.db", "desktop.ini", "ehthumbs.db"})

IDE_METADATA_NAMES = frozenset(
    {
        "workspace.xml",
        "vcs.xml",
        "uidesigner.xml",
        "profiles_settings.xml",
        "shelf",
    }
)

BINARY_EXTENSIONS = frozenset(
    {
        ".7z",
        ".a",
        ".apk",
        ".avi",
        ".bin",
        ".bmp",
        ".class",
        ".db",
        ".dll",
        ".dylib",
        ".eot",
        ".exe",
        ".gif",
        ".gz",
        ".ico",
        ".jar",
        ".jpeg",
        ".jpg",
        ".lib",
        ".m4a",
        ".mkv",
        ".mov",
        ".mp3",
        ".mp4",
        ".o",
        ".otf",
        ".pdf",
        ".png",
        ".pyc",
        ".pyo",
        ".so",
        ".sqlite",
        ".sqlite3",
        ".tar",
        ".tif",
        ".tiff",
        ".ttf",
        ".wasm",
        ".webp",
        ".woff",
        ".woff2",
        ".xz",
        ".zip",
    }
)

GENERATED_OR_VENDOR_DIRECTORIES = frozenset(
    {
        "node_modules",
        "vendor",
        "third_party",
        "dist",
        "build",
        "coverage",
        "site-packages",
        ".next",
        ".nuxt",
        ".output",
    }
)

GENERATED_FILE_SUFFIXES = (
    ".min.js",
    ".min.css",
    ".map",
    ".generated.cs",
    ".generated.ts",
    ".pb.go",
    ".pb.cc",
    ".pb.h",
)

BINARY_DIFF_MARKER = re.compile(r"(?im)^\s*(?:Binary files?.* differ|GIT binary patch)\s*$")

FILTERED_FILE_SECTION_PREFIX = "filtered_file_section:"

FILTERING_POLICY_METADATA = {
    "version": "f4-file-filtering-v2",
    "excluded_categories": [
        "binary_diff_placeholder",
        "binary_file",
        "dependency_lockfile",
        "generated_file",
        "generated_or_vendor_content",
        "ide_metadata",
        "os_metadata",
        "email",
        "public_ipv4",
    ],
    "mixed_commit_handling": "retain_all_substantive_file_sections",
    "sensitive_content_scan": "secrets_before_filtering_personal_data_at_section_level",
    "personal_data_policy": (
        "exclude_affected_file_section; reject_target_message; reject_credential_secrets"
    ),
    "preserved_content": [
        "CI configuration",
        "LICENSE and NOTICE files",
        "project-level VS Code settings",
        "source files in mixed commits",
    ],
}


@dataclass(frozen=True)
class FilteringResult:
    """Filtered commit and an auditable summary of removed file sections."""

    record: CommitRecord | None
    removed_by_reason: dict[str, int]
    rejection_reason: str | None


def _path_candidates(path: str) -> tuple[str, ...]:
    """Return both sides of a stored rename path, if present."""
    candidates = []
    for candidate in path.split(" -> ", maxsplit=1):
        normalized = candidate.strip().strip('"').replace("\\", "/")
        while normalized.startswith(("./", "a/", "b/")):
            normalized = normalized[2:]
        if normalized:
            candidates.append(normalized)
    return tuple(candidates)


def classify_file_path(path: str) -> str | None:
    """Return a stable exclusion category, or None when the path is retained."""
    candidates = _path_candidates(path)
    if not candidates:
        return None

    # Renames are kept when at least one side is a substantive source file.
    candidate_reasons = [_classify_single_path(candidate) for candidate in candidates]
    if any(reason is None for reason in candidate_reasons):
        return None
    if len(set(candidate_reasons)) == 1:
        return candidate_reasons[0]
    return "mixed_metadata_paths"


def _classify_single_path(path: str) -> str | None:
    normalized = path.lstrip("/")
    pure_path = PurePosixPath(normalized)
    name = pure_path.name.casefold()
    parts = tuple(part.casefold() for part in pure_path.parts)

    if name in OS_METADATA_NAMES or name.startswith("._"):
        return "os_metadata"

    if name in LOCKFILE_NAMES or name.endswith(".lock"):
        return "dependency_lockfile"

    if any(part in GENERATED_OR_VENDOR_DIRECTORIES for part in parts[:-1]):
        return "generated_or_vendor_content"

    if any(part == ".idea" for part in parts):
        if name in IDE_METADATA_NAMES or name.endswith(".iml"):
            return "ide_metadata"
    if ".vscode" in parts and ".ropeproject" in parts:
        return "ide_metadata"

    if name.endswith(GENERATED_FILE_SUFFIXES):
        return "generated_file"

    if pure_path.suffix.casefold() in BINARY_EXTENSIONS:
        return "binary_file"

    return None


def classify_file_section(section: FileSection) -> str | None:
    """Classify a file section using its path and diff content."""
    path_reason = classify_file_path(section.path)
    if path_reason is not None:
        return path_reason
    if BINARY_DIFF_MARKER.search(section.diff):
        return "binary_diff_placeholder"
    return None


def filter_commit_record(
    record: CommitRecord,
    *,
    additional_exclusion_reasons: dict[int, tuple[str, ...]] | None = None,
) -> FilteringResult:
    """Remove low-signal sections without discarding mixed substantive commits."""
    kept_sections: list[FileSection] = []
    removed: Counter[str] = Counter()

    extra_reasons = additional_exclusion_reasons or {}
    for index, section in enumerate(record.file_sections):
        reason = classify_file_section(section)
        if reason is not None:
            removed[reason] += 1
            continue
        personal_reasons = extra_reasons.get(index, ())
        if personal_reasons:
            for personal_reason in personal_reasons:
                removed[personal_reason] += 1
            continue
        kept_sections.append(section)

    if not kept_sections:
        if len(removed) == 1:
            category = next(iter(removed))
            rejection_reason = f"all_files_filtered_{category}"
        else:
            rejection_reason = "all_files_filtered_mixed_noise"
        return FilteringResult(
            record=None,
            removed_by_reason=dict(sorted(removed.items())),
            rejection_reason=rejection_reason,
        )

    return FilteringResult(
        record=replace(record, file_sections=tuple(kept_sections)),
        removed_by_reason=dict(sorted(removed.items())),
        rejection_reason=None,
    )
