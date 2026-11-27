import sqlite3

from scripts.extract_repository_families import extract_repository_families


def test_shared_git_objects_group_repositories_across_splits(tmp_path):
    db = tmp_path / "audit.sqlite3"
    connection = sqlite3.connect(db)
    connection.execute(
        """
        CREATE TABLE raw_commit_locations (
            commit_hash TEXT NOT NULL,
            repository TEXT NOT NULL,
            split TEXT NOT NULL,
            occurrences INTEGER NOT NULL,
            PRIMARY KEY (commit_hash, repository, split)
        ) WITHOUT ROWID
        """
    )
    connection.executemany(
        "INSERT INTO raw_commit_locations VALUES(?, ?, ?, ?)",
        [
            ("hash-1", "org/a", "validation", 1),
            ("hash-1", "org/b", "test", 1),
            ("hash-2", "org/a", "validation", 1),
            ("hash-2", "org/b", "test", 1),
            ("hash-3", "org/c", "train", 1),
            ("hash-3", "org/d", "train", 1),
        ],
    )
    connection.commit()
    connection.close()

    report = extract_repository_families(db)

    assert report["shared_commit_hashes"] == 2
    assert report["family_count"] == 1
    assert report["repository_count_in_families"] == 2
    family = report["families"][0]
    assert family["repositories"] == ["org/a", "org/b"]
    assert family["recommended_split"] == "validation"
    assert family["shared_commit_hashes"] == 2
    assert report["repository_to_family"]["org/a"] == family["family_id"]
    assert "org/c" not in report["repository_to_family"]
