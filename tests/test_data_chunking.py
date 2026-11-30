from gitmind_commit_model.data.chunking import (
    chunk_commit_record,
    pack_commit_record,
    split_token_ids,
)
from gitmind_commit_model.data.records import (
    CommitRecord,
    FileSection,
)


class FakeTokenizer:
    """A deterministic tokenizer for unit tests."""

    def __init__(self) -> None:
        self.vocabulary = {}
        self.reverse_vocabulary = {}

    def encode(
        self,
        text: str,
        add_special_tokens: bool = True,
    ) -> list[int]:
        tokens = []

        for word in text.split():
            if word not in self.vocabulary:
                token_id = len(self.vocabulary) + 10
                self.vocabulary[word] = token_id
                self.reverse_vocabulary[token_id] = word

            tokens.append(self.vocabulary[word])

        if add_special_tokens:
            return [1, *tokens, 2]

        return tokens

    def decode(
        self,
        token_ids: list[int],
        skip_special_tokens: bool = True,
    ) -> str:
        return " ".join(
            self.reverse_vocabulary[token_id]
            for token_id in token_ids
            if token_id in self.reverse_vocabulary
        )

    def num_special_tokens_to_add(self, pair: bool = False) -> int:
        return 2


def make_record() -> CommitRecord:
    return CommitRecord(
        repository="example/project",
        commit_hash="abc123",
        language="Python",
        license="MIT License",
        target_message="fix(api): correct user lookup",
        file_sections=(
            FileSection(
                path="src/user.py",
                change_type="MODIFY",
                diff=" ".join(f"token{i}" for i in range(100)),
            ),
        ),
    )


def test_split_token_ids_preserves_all_tokens() -> None:
    tokens = list(range(100))

    chunks = split_token_ids(
        tokens,
        max_tokens=20,
        overlap_tokens=5,
    )

    assert len(chunks) > 1
    assert all(len(chunk) <= 20 for chunk in chunks)

    covered = {token for chunk in chunks for token in chunk}

    assert covered == set(tokens)


def test_split_token_ids_rejects_invalid_overlap() -> None:
    try:
        split_token_ids(
            [1, 2, 3],
            max_tokens=5,
            overlap_tokens=5,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid overlap should raise ValueError.")


def test_chunk_commit_record_respects_token_budget() -> None:
    tokenizer = FakeTokenizer()

    chunks = chunk_commit_record(
        make_record(),
        tokenizer,
        max_source_tokens=20,
        overlap_tokens=3,
    )

    assert len(chunks) > 1

    for chunk in chunks:
        actual_length = len(
            tokenizer.encode(
                chunk.input_text,
                add_special_tokens=True,
            )
        )

        assert actual_length <= 20
        assert chunk.input_token_count == actual_length


def test_chunks_keep_commit_metadata_and_target() -> None:
    tokenizer = FakeTokenizer()

    chunks = chunk_commit_record(
        make_record(),
        tokenizer,
        max_source_tokens=20,
        overlap_tokens=3,
    )

    for chunk in chunks:
        assert chunk.repository == "example/project"
        assert chunk.commit_hash == "abc123"
        assert chunk.target_message == "fix(api): correct user lookup"
        assert chunk.file_path == "src/user.py"
        assert chunk.file_section_index == 0
        assert chunk.source_token_count == 100

    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))

    assert all(chunk.chunk_count == len(chunks) for chunk in chunks)


def test_multi_file_chunks_keep_section_indexes() -> None:
    record = make_record()

    record = CommitRecord(
        repository=record.repository,
        commit_hash=record.commit_hash,
        language=record.language,
        license=record.license,
        target_message=record.target_message,
        file_sections=(
            *record.file_sections,
            FileSection(
                path="src/second.py",
                change_type="ADD",
                diff=" ".join(f"second{i}" for i in range(50)),
            ),
        ),
    )

    chunks = chunk_commit_record(
        record,
        FakeTokenizer(),
        max_source_tokens=20,
        overlap_tokens=3,
    )

    assert {chunk.file_section_index for chunk in chunks} == {0, 1}

    assert {chunk.file_path for chunk in chunks} == {"src/user.py", "src/second.py"}

    assert all(chunk.source_token_count == 100 for chunk in chunks if chunk.file_section_index == 0)

    assert all(chunk.source_token_count == 50 for chunk in chunks if chunk.file_section_index == 1)


def test_pack_commit_record_preserves_all_files_as_one_input() -> None:
    record = make_record()
    record = CommitRecord(
        repository=record.repository,
        commit_hash=record.commit_hash,
        language=record.language,
        license=record.license,
        target_message=record.target_message,
        file_sections=(
            FileSection("src/user.py", "MODIFY", "change user lookup"),
            FileSection("tests/test_user.py", "ADD", "test user lookup"),
        ),
    )
    tokenizer = FakeTokenizer()

    packed = pack_commit_record(record, tokenizer, max_source_tokens=64)

    assert packed is not None
    assert packed.chunk_index == 0
    assert packed.chunk_count == 1
    assert packed.file_section_index == -1
    assert packed.file_path == "[COMMIT]"
    assert packed.change_type == "COMMIT"
    assert "src/user.py" in packed.input_text
    assert "tests/test_user.py" in packed.input_text
    assert "change user lookup" in packed.input_text
    assert "test user lookup" in packed.input_text
    assert packed.target_message == record.target_message
    assert packed.input_token_count == len(packed.input_ids)
    assert packed.input_token_count <= 64


def test_pack_commit_record_rejects_oversized_commit_without_truncating() -> None:
    record = make_record()
    record = CommitRecord(
        repository=record.repository,
        commit_hash=record.commit_hash,
        language=record.language,
        license=record.license,
        target_message=record.target_message,
        file_sections=(
            FileSection("src/one.py", "MODIFY", " ".join(f"one{i}" for i in range(30))),
            FileSection("src/two.py", "MODIFY", " ".join(f"two{i}" for i in range(30))),
        ),
    )

    packed = pack_commit_record(record, FakeTokenizer(), max_source_tokens=20)

    assert packed is None
