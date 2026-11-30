from gitmind_commit_model.data.filtering import (
    classify_file_path,
    filter_commit_record,
)
from gitmind_commit_model.data.records import CommitRecord, FileSection


def make_record(*sections: FileSection) -> CommitRecord:
    return CommitRecord(
        repository="example/project",
        commit_hash="abc123",
        language="Python",
        license="MIT License",
        target_message="Improve request validation",
        file_sections=sections,
    )


def section(path: str, diff: str = "@@ -1 +1 @@\n-old\n+new") -> FileSection:
    return FileSection(path=path, change_type="MODIFIED", diff=diff)


def test_filters_common_dependency_lockfiles_case_insensitively() -> None:
    assert classify_file_path("package-lock.json") == "dependency_lockfile"
    assert classify_file_path("frontend/Yarn.lock") == "dependency_lockfile"
    assert classify_file_path("go.sum") == "dependency_lockfile"


def test_filters_os_and_known_ide_metadata_but_not_project_config() -> None:
    assert classify_file_path(".DS_Store") == "os_metadata"
    assert classify_file_path("src/._index.ts") == "os_metadata"
    assert classify_file_path(".idea/workspace.xml") == "ide_metadata"
    assert classify_file_path(".vscode/settings.json") is None
    assert classify_file_path(".github/workflows/ci.yml") is None


def test_filters_binary_and_generated_artifacts() -> None:
    assert classify_file_path("assets/logo.PNG") == "binary_file"
    assert classify_file_path("gradle/wrapper/gradle-wrapper.jar") == "binary_file"
    assert classify_file_path("node_modules/pkg/index.js") == "generated_or_vendor_content"
    assert classify_file_path("src/api.pb.go") == "generated_file"
    assert classify_file_path("src/api.go") is None


def test_binary_placeholder_is_removed_even_with_text_extension() -> None:
    record = make_record(section("docs/diagram.md", "Binary files differ"))
    result = filter_commit_record(record)
    assert result.record is None
    assert result.rejection_reason == "all_files_filtered_binary_diff_placeholder"


def test_mixed_commit_keeps_substantive_files_and_reports_removed_categories() -> None:
    record = make_record(
        section("package-lock.json"),
        section(".DS_Store"),
        section("src/validator.py"),
        section(".github/workflows/ci.yml"),
    )
    result = filter_commit_record(record)
    assert result.record is not None
    assert [item.path for item in result.record.file_sections] == [
        "src/validator.py",
        ".github/workflows/ci.yml",
    ]
    assert result.removed_by_reason == {
        "dependency_lockfile": 1,
        "os_metadata": 1,
    }
    assert result.rejection_reason is None


def test_rename_is_kept_when_new_path_is_substantive() -> None:
    assert classify_file_path("package-lock.json -> src/lock_manager.py") is None


def test_license_changes_are_not_silently_removed() -> None:
    assert classify_file_path("LICENSE") is None
    assert classify_file_path("NOTICE") is None


def test_all_noise_commit_gets_specific_rejection_reason() -> None:
    record = make_record(
        section("package-lock.json"),
        section("yarn.lock"),
    )
    result = filter_commit_record(record)
    assert result.record is None
    assert result.rejection_reason == "all_files_filtered_dependency_lockfile"
    assert result.removed_by_reason == {"dependency_lockfile": 2}


class CharacterTokenizer:
    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        encoded = [ord(character) + 3 for character in text]
        return [1, *encoded, 2] if add_special_tokens else encoded

    def decode(self, token_ids: list[int], skip_special_tokens: bool = True) -> str:
        values = [value for value in token_ids if value not in {1, 2}]
        return "".join(chr(value - 3) for value in values)

    def num_special_tokens_to_add(self, pair: bool = False) -> int:
        return 2


def test_dataset_builder_applies_file_filter_and_tracks_removed_sections() -> None:
    from collections import Counter

    from gitmind_commit_model.data.dataset_builder import prepare_commit_examples

    row = {
        "repo": "example/project",
        "hash": "abc123",
        "message": "Fix request validation",
        "language": "Python",
        "license": "MIT License",
        "mods": [
            {
                "old_path": "package-lock.json",
                "new_path": "package-lock.json",
                "change_type": "MODIFIED",
                "diff": "@@ -1 +1 @@\n-old-lock\n+new-lock",
            },
            {
                "old_path": "src/app.py",
                "new_path": "src/app.py",
                "change_type": "MODIFIED",
                "diff": "@@ -1 +1 @@\n-old\n+new",
            },
        ],
    }
    filtered_counts: Counter[str] = Counter()

    examples, reason = prepare_commit_examples(
        row,
        CharacterTokenizer(),
        source_row_index=7,
        max_source_tokens=256,
        overlap_tokens=16,
        filtering_counts=filtered_counts,
    )

    assert reason is None
    assert len(examples) == 1
    assert examples[0]["file_path"] == "src/app.py"
    assert filtered_counts == {"filtered_file_section:dependency_lockfile": 1}


def test_builder_rejects_all_noise_and_keeps_filter_counts() -> None:
    from collections import Counter

    from gitmind_commit_model.data.dataset_builder import prepare_commit_examples

    row = {
        "repo": "example/project",
        "hash": "def456",
        "message": "Refresh dependencies",
        "language": "JavaScript",
        "license": "MIT License",
        "mods": [
            {
                "old_path": "package-lock.json",
                "new_path": "package-lock.json",
                "change_type": "MODIFIED",
                "diff": "@@ -1 +1 @@\n-old\n+new",
            }
        ],
    }
    filtered_counts: Counter[str] = Counter()

    examples, reason = prepare_commit_examples(
        row,
        CharacterTokenizer(),
        source_row_index=8,
        filtering_counts=filtered_counts,
    )

    assert examples == []
    assert reason == "all_files_filtered_dependency_lockfile"
    assert filtered_counts == {"filtered_file_section:dependency_lockfile": 1}


def test_manifest_separates_filtered_sections_from_rejected_commits(tmp_path) -> None:
    import json

    from gitmind_commit_model.data.dataset_pipeline import DatasetBuildRegistry

    registry = DatasetBuildRegistry(tmp_path / "registry.sqlite3", "fingerprint")
    try:
        registry.split_state("train")
        registry.connection.execute(
            "UPDATE split_state SET rejected_json=? WHERE split='train'",
            (
                json.dumps(
                    {
                        "invalid_record": 3,
                        "filtered_file_section:dependency_lockfile": 7,
                        "filtered_file_section:os_metadata": 2,
                    }
                ),
            ),
        )
        registry.connection.commit()
        registry.write_manifest(
            tmp_path,
            {"expected_splits": ["train"], "dataset": "unit-test"},
        )
    finally:
        registry.close()

    manifest = json.loads((tmp_path / "manifest.json").read_text())
    split = manifest["splits"]["train"]
    assert split["rejected"] == {"invalid_record": 3}
    assert split["filtered_file_sections"] == {
        "dependency_lockfile": 7,
        "os_metadata": 2,
    }


def test_personal_data_file_section_is_removed_but_other_files_are_kept() -> None:
    from gitmind_commit_model.data.real_commit_experiment import (
        find_personal_data_file_sections,
    )

    record = make_record(
        section("src/contact.py", "+OWNER = 'alice@private-company.dev'"),
        section("src/core.py", "+def calculate_total(value):\n+    return value * 2"),
        section("tests/network.py", "+HOST = '127.0.0.1'"),
        section("docs/network.md", "+Example IP: 192.0.2.10"),
    )
    personal_sections = find_personal_data_file_sections(record)
    assert personal_sections == {0: ("email",)}

    result = filter_commit_record(
        record,
        additional_exclusion_reasons=personal_sections,
    )
    assert result.record is not None
    assert [item.path for item in result.record.file_sections] == [
        "src/core.py",
        "tests/network.py",
        "docs/network.md",
    ]
    assert result.removed_by_reason == {"email": 1}


def test_public_ip_file_section_is_removed() -> None:
    from gitmind_commit_model.data.real_commit_experiment import (
        find_personal_data_file_sections,
    )

    record = make_record(
        section("src/config.py", "+SERVICE_HOST = '8.8.8.8'"),
        section("src/main.py"),
    )
    reasons = find_personal_data_file_sections(record)
    assert reasons == {0: ("public_ipv4",)}
    result = filter_commit_record(record, additional_exclusion_reasons=reasons)
    assert result.record is not None
    assert [item.path for item in result.record.file_sections] == ["src/main.py"]


def test_dataset_builder_excludes_email_section_and_keeps_code_section() -> None:
    from collections import Counter

    from gitmind_commit_model.data.dataset_builder import prepare_commit_examples

    row = {
        "repo": "example/project",
        "hash": "1234567890abcdef",
        "message": "Fix request validation",
        "language": "Python",
        "license": "MIT License",
        "mods": [
            {
                "old_path": "src/contact.py",
                "new_path": "src/contact.py",
                "change_type": "MODIFIED",
                "diff": "+OWNER = 'alice@private-company.dev'",
            },
            {
                "old_path": "src/validator.py",
                "new_path": "src/validator.py",
                "change_type": "MODIFIED",
                "diff": "+def validate(value):\n+    return value is not None",
            },
        ],
    }
    filtered = Counter()
    examples, reason = prepare_commit_examples(
        row,
        CharacterTokenizer(),
        source_row_index=99,
        max_source_tokens=256,
        filtering_counts=filtered,
    )
    assert reason is None
    assert len(examples) == 1
    assert examples[0]["file_path"] == "src/validator.py"
    assert filtered["filtered_file_section:email"] == 1


def test_dataset_builder_rejects_personal_data_in_target_message() -> None:
    from collections import Counter

    from gitmind_commit_model.data.dataset_builder import prepare_commit_examples

    row = {
        "repo": "example/project",
        "hash": "abcdef123456",
        "message": "Fix contact for alice@private-company.dev",
        "language": "Python",
        "license": "MIT License",
        "mods": [
            {
                "old_path": "src/app.py",
                "new_path": "src/app.py",
                "change_type": "MODIFIED",
                "diff": "+return True",
            }
        ],
    }
    filtered = Counter()
    examples, reason = prepare_commit_examples(
        row,
        CharacterTokenizer(),
        source_row_index=100,
        filtering_counts=filtered,
    )
    assert examples == []
    assert reason == "personal_data_in_target"
    assert filtered["rejected_target_personal_data:email"] == 1


def test_dataset_builder_rejects_credential_even_if_in_filtered_lockfile() -> None:
    from collections import Counter

    from gitmind_commit_model.data.dataset_builder import prepare_commit_examples

    row = {
        "repo": "example/project",
        "hash": "abcdef123457",
        "message": "Refresh dependencies",
        "language": "JavaScript",
        "license": "MIT License",
        "mods": [
            {
                "old_path": "package-lock.json",
                "new_path": "package-lock.json",
                "change_type": "MODIFIED",
                "diff": "+token=ghp_123456789012345678901234567890123456",
            },
            {
                "old_path": "src/app.js",
                "new_path": "src/app.js",
                "change_type": "MODIFIED",
                "diff": "+console.log('ok')",
            },
        ],
    }
    filtered = Counter()
    examples, reason = prepare_commit_examples(
        row,
        CharacterTokenizer(),
        source_row_index=101,
        filtering_counts=filtered,
    )
    assert examples == []
    assert reason == "potential_sensitive_content"
    assert filtered["rejected_secret:github_token"] == 1


def test_dataset_builder_supports_commit_level_fit_only_supervision() -> None:
    from gitmind_commit_model.data.dataset_builder import prepare_commit_examples

    row = {
        "repo": "example/project",
        "hash": "commit-level-001",
        "message": "Fix request validation",
        "language": "Python",
        "license": "MIT License",
        "mods": [
            {
                "old_path": "src/validator.py",
                "new_path": "src/validator.py",
                "change_type": "MODIFIED",
                "diff": "@@ -1 +1 @@\n-old validation\n+new validation",
            },
            {
                "old_path": "tests/test_validator.py",
                "new_path": "tests/test_validator.py",
                "change_type": "MODIFIED",
                "diff": "@@ -1 +1 @@\n-old test\n+new test",
            },
        ],
    }

    examples, reason = prepare_commit_examples(
        row,
        CharacterTokenizer(),
        source_row_index=12,
        max_source_tokens=256,
        chunking_strategy="commit_level_fit_only",
    )

    assert reason is None
    assert len(examples) == 1
    assert examples[0]["file_path"] == "[COMMIT]"
    assert examples[0]["change_type"] == "COMMIT"
    assert examples[0]["file_section_index"] == -1
    assert examples[0]["chunk_index"] == 0
    assert examples[0]["chunk_count"] == 1
    assert examples[0]["source_length"] <= 256
