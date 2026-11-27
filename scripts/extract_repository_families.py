"""Extract repository-family links from shared raw Git commit objects."""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}
        self.rank: dict[str, int] = {}

    def find(self, value: str) -> str:
        self.parent.setdefault(value, value)
        self.rank.setdefault(value, 0)
        if self.parent[value] != value:
            self.parent[value] = self.find(self.parent[value])
        return self.parent[value]

    def union(self, left: str, right: str) -> None:
        root_left = self.find(left)
        root_right = self.find(right)
        if root_left == root_right:
            return
        if self.rank[root_left] < self.rank[root_right]:
            root_left, root_right = root_right, root_left
        self.parent[root_right] = root_left
        if self.rank[root_left] == self.rank[root_right]:
            self.rank[root_left] += 1


def extract_repository_families(database_path: Path) -> dict[str, Any]:
    connection = sqlite3.connect(
        f"file:{database_path.expanduser().resolve()}?mode=ro",
        uri=True,
        timeout=60,
    )
    connection.execute("PRAGMA query_only=ON")
    connection.execute("PRAGMA busy_timeout=60000")
    union_find = UnionFind()
    repository_splits: dict[str, set[str]] = {}
    family_hash_counts: Counter[tuple[str, str]] = Counter()
    shared_hashes = 0
    shared_hashes_by_split_pair: Counter[str] = Counter()

    try:
        cursor = connection.execute(
            """
            SELECT commit_hash, repository, split
            FROM raw_commit_locations
            ORDER BY commit_hash, repository, split
            """
        )
        current_hash: str | None = None
        repositories: set[str] = set()
        splits: set[str] = set()

        def finalize_hash() -> None:
            nonlocal shared_hashes
            if len(repositories) < 2 or len(splits) < 2:
                return
            shared_hashes += 1
            split_pair = "+".join(sorted(splits, key=("train", "validation", "test").index))
            shared_hashes_by_split_pair[split_pair] += 1
            ordered_repos = sorted(repositories)
            anchor = ordered_repos[0]
            for repository in ordered_repos:
                union_find.find(repository)
                for split in splits:
                    repository_splits.setdefault(repository, set()).add(split)
                if repository != anchor:
                    union_find.union(anchor, repository)
                    family_hash_counts[(anchor, repository)] += 1

        for commit_hash, repository, split in cursor:
            commit_hash = str(commit_hash)
            repository = str(repository).strip().casefold()
            split = str(split)
            if current_hash is not None and commit_hash != current_hash:
                finalize_hash()
                repositories = set()
                splits = set()
            current_hash = commit_hash
            repositories.add(repository)
            splits.add(split)

        if current_hash is not None:
            finalize_hash()
    finally:
        connection.close()

    components: dict[str, list[str]] = {}
    for repository in union_find.parent:
        components.setdefault(union_find.find(repository), []).append(repository)

    families: list[dict[str, Any]] = []
    repo_to_family: dict[str, str] = {}
    split_order = ("train", "validation", "test")
    for component in components.values():
        members = sorted(component)
        if len(members) < 2:
            continue
        family_id = "family-" + str(len(families) + 1).zfill(3)
        member_splits = {
            member: sorted(
                repository_splits.get(member, set()),
                key=split_order.index,
            )
            for member in members
        }
        all_splits = {split for values in member_splits.values() for split in values}
        preferred_split = min(all_splits, key=split_order.index)
        evidence_pairs = []
        evidence_hashes = 0
        for (left, right), count in family_hash_counts.items():
            if left in members and right in members:
                evidence_pairs.append(
                    {"repositories": [left, right], "shared_commit_hashes": count}
                )
                evidence_hashes += count
        family = {
            "family_id": family_id,
            "repositories": members,
            "source_splits": member_splits,
            "split_spans": sorted(all_splits, key=split_order.index),
            "recommended_split": preferred_split,
            "shared_commit_hashes": evidence_hashes,
            "evidence_pairs": sorted(
                evidence_pairs,
                key=lambda item: (
                    -item["shared_commit_hashes"],
                    item["repositories"],
                ),
            ),
        }
        families.append(family)
        for member in members:
            repo_to_family[member] = family_id

    families.sort(key=lambda item: (-item["shared_commit_hashes"], item["repositories"]))
    # Renumber after sorting to guarantee stable IDs for identical evidence.
    repo_to_family.clear()
    for index, family in enumerate(families, start=1):
        family_id = f"family-{index:03d}"
        family["family_id"] = family_id
        for member in family["repositories"]:
            repo_to_family[member] = family_id

    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "evidence_source": str(database_path.expanduser().resolve()),
        "evidence_rule": (
            "same raw Git commit object hash appears in more than one repository "
            "and more than one official split"
        ),
        "shared_commit_hashes": shared_hashes,
        "split_combinations": dict(sorted(shared_hashes_by_split_pair.items())),
        "family_count": len(families),
        "repository_count_in_families": len(repo_to_family),
        "families": families,
        "repository_to_family": repo_to_family,
        "assignment_policy": (
            "all repositories in a family must stay in the earliest official split "
            "represented by any family member"
        ),
        "near_duplicate_relationships_included": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-db", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = extract_repository_families(args.audit_db)
    destination = args.output.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "shared_commit_hashes": report["shared_commit_hashes"],
                "family_count": report["family_count"],
                "repository_count_in_families": report["repository_count_in_families"],
                "split_combinations": report["split_combinations"],
                "output": str(destination),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
