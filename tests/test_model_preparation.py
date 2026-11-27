from types import SimpleNamespace

import pytest

from scripts.validate_model_assets import validate_model_tokenizer


class RobertaTokenizerFast:
    def __init__(self, vocabulary_size=32100, max_length=512):
        self.vocabulary_size = vocabulary_size
        self.model_max_length = max_length
        self.special_tokens_map = {"eos_token": "</s>", "pad_token": "<pad>"}

    def __len__(self):
        return self.vocabulary_size

    def encode(self, text, add_special_tokens=True):
        return [1, 2] if add_special_tokens else [2]

    def decode(self, token_ids, skip_special_tokens=True):
        return "probe"


def fake_config(**overrides):
    values = {
        "model_type": "t5",
        "architectures": ["T5ForConditionalGeneration"],
        "vocab_size": 32100,
        "d_model": 512,
        "d_ff": 2048,
        "num_layers": 6,
        "num_decoder_layers": 6,
        "num_heads": 8,
        "n_positions": 512,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_model_tokenizer_compatibility_passes_for_pinned_codet5_shape():
    result = validate_model_tokenizer(
        fake_config(),
        RobertaTokenizerFast(),
        model_revision="b1ee9570c289f21b5922b9c768a1ce12957bf968",
        expected_source_length=512,
        expected_target_length=128,
        expected_vocab_size=32100,
    )
    assert result["model_type"] == "t5"
    assert result["encoder_layers"] == 6
    assert result["tokenizer_vocab_size"] == 32100


def test_model_tokenizer_rejects_vocab_mismatch():
    with pytest.raises(ValueError, match="vocab mismatch"):
        validate_model_tokenizer(
            fake_config(),
            RobertaTokenizerFast(vocabulary_size=32000),
            model_revision="b1ee9570c289f21b5922b9c768a1ce12957bf968",
            expected_source_length=512,
            expected_target_length=128,
            expected_vocab_size=32100,
        )


def test_model_tokenizer_rejects_overlong_source():
    with pytest.raises(ValueError, match="exceeds model limit"):
        validate_model_tokenizer(
            fake_config(),
            RobertaTokenizerFast(),
            model_revision="b1ee9570c289f21b5922b9c768a1ce12957bf968",
            expected_source_length=768,
            expected_target_length=128,
            expected_vocab_size=32100,
        )


def test_model_tokenizer_rejects_wrong_architecture():
    with pytest.raises(ValueError, match="architecture"):
        validate_model_tokenizer(
            fake_config(architectures=["T5Model"]),
            RobertaTokenizerFast(),
            model_revision="b1ee9570c289f21b5922b9c768a1ce12957bf968",
            expected_source_length=512,
            expected_target_length=128,
            expected_vocab_size=32100,
        )
