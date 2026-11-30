from __future__ import annotations

from typing import Any

from scripts.prepare_supervision_comparison import reconstruct_commit


class CharacterTokenizer:
    """Tiny deterministic tokenizer for reconstruction unit tests."""

    eos_id = 1000

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        ids = [ord(character) for character in text]
        return ids + ([self.eos_id] if add_special_tokens else [])

    def decode(self, token_ids: list[int], skip_special_tokens: bool = True) -> str:
        ids = [token_id for token_id in token_ids if token_id != self.eos_id]
        return "".join(chr(token_id) for token_id in ids)


def build_rows(*, corrupt_overlap: bool = False) -> list[dict[str, Any]]:
    tokenizer = CharacterTokenizer()
    path = "src/example.py"
    change_type = "MODIFY"
    header = f"File: {path}\nChange type: {change_type}\nDiff:\n"
    body = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    body_ids = tokenizer.encode(body, add_special_tokens=False)
    windows = [body_ids[:40], body_ids[8:48], body_ids[16:]]
    if corrupt_overlap:
        windows[1][0] = ord("!")
    labels = tokenizer.encode("fix: improve example handling")
    rows = []
    for index, window in enumerate(windows):
        rows.append(
            {
                "commit_id": "commit-1",
                "source_row_index": 7,
                "repository": "owner/repository",
                "commit_hash": "abc123",
                "license": "MIT License",
                "file_path": path,
                "change_type": change_type,
                "file_section_index": 0,
                "chunk_index": index,
                "chunk_count": len(windows),
                "input_ids": tokenizer.encode(
                    header + tokenizer.decode(window, skip_special_tokens=True)
                ),
                "labels": labels,
            }
        )
    return rows


def test_reconstruct_commit_recovers_overlapping_windows_exactly() -> None:
    tokenizer = CharacterTokenizer()
    result, error = reconstruct_commit(build_rows(), tokenizer, max_source_tokens=512)

    assert error is None
    assert result is not None
    assert result["reconstruction_verified"] is True
    assert result["historical_chunk_count"] == 3
    assert result["overlap_sizes"] == [32, 32]
    assert result["reference"] == "fix: improve example handling"
    assert result["commit_input_ids"] == tokenizer.encode(
        "File: src/example.py\n"
        "Change type: MODIFY\n"
        "Diff:\n"
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    )
    assert len(result["commit_input_ids"]) <= 512


def test_reconstruct_commit_rejects_broken_overlap() -> None:
    result, error = reconstruct_commit(
        build_rows(corrupt_overlap=True),
        CharacterTokenizer(),
        max_source_tokens=512,
    )

    assert result is None
    assert error == "overlap_not_recoverable"
