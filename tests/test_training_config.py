from pathlib import Path

import pytest

from gitmind_commit_model.training.runner import (
    load_training_config,
    resolve_bf16_support,
    resolve_mixed_precision,
    resolve_tf32,
)


def test_cloud_profile_uses_cuda_and_safe_worker_count():
    root = Path(__file__).parents[1]
    config = load_training_config(root / "configs" / "training.cloud.yaml")
    assert config["device"] == "cuda"
    assert config["dataloader_num_workers"] == 0
    assert config["revision"] == "b1ee9570c289f21b5922b9c768a1ce12957bf968"


def test_unknown_config_keys_are_rejected(tmp_path):
    path = tmp_path / "invalid.yaml"
    path.write_text("batch_size: 4\nunexpected: true\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown training config keys"):
        load_training_config(path)


def test_config_must_be_a_mapping(tmp_path):
    path = tmp_path / "invalid.yaml"
    path.write_text("- item\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must be a YAML mapping"):
        load_training_config(path)


def test_tf32_is_disabled_on_turing_t4():
    assert resolve_tf32(cuda=True, compute_capability=(7, 5)) is False


def test_tf32_is_enabled_on_ampere_and_newer():
    assert resolve_tf32(cuda=True, compute_capability=(8, 0)) is True
    assert resolve_tf32(cuda=True, compute_capability=(9, 0)) is True


def test_tf32_is_disabled_without_cuda_or_capability():
    assert resolve_tf32(cuda=False, compute_capability=None) is False
    assert resolve_tf32(cuda=True, compute_capability=None) is False


def test_bf16_requires_native_ampere_or_newer_support():
    # PyTorch may report emulated BF16 support on Turing; T4 must use FP16.
    assert not resolve_bf16_support(
        cuda=True, compute_capability=(7, 5), runtime_supported=True
    )
    assert resolve_bf16_support(
        cuda=True, compute_capability=(8, 0), runtime_supported=True
    )
    assert not resolve_bf16_support(
        cuda=False, compute_capability=None, runtime_supported=True
    )


def test_auto_precision_prefers_bf16_when_supported():
    assert resolve_mixed_precision(cuda=True, precision="auto", bf16_supported=True) == (
        True,
        False,
    )


def test_auto_precision_falls_back_to_fp16():
    assert resolve_mixed_precision(cuda=True, precision="auto", bf16_supported=False) == (
        False,
        True,
    )


def test_auto_precision_uses_fp32_on_cpu():
    assert resolve_mixed_precision(cuda=False, precision="auto", bf16_supported=False) == (
        False,
        False,
    )


def test_explicit_bf16_requires_gpu_support():
    with pytest.raises(RuntimeError, match="does not support it"):
        resolve_mixed_precision(cuda=True, precision="bf16", bf16_supported=False)



def test_hierarchical_cloud_profile_selects_commit_level_mode():
    root = Path(__file__).parents[1]
    config = load_training_config(root / "configs" / "training.hierarchical.cloud.yaml")
    assert config["model_mode"] == "hierarchical"
    assert config["device"] == "cuda"
    assert config["dataloader_num_workers"] == 0


def test_default_runner_mode_remains_standard():
    from gitmind_commit_model.training.runner import _DEFAULTS

    assert _DEFAULTS["model_mode"] == "standard"
