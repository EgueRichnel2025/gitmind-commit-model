import pytest

from gitmind_commit_model.evaluation.metrics import (
    aggregate_scores,
    normalize_text,
    paired_bootstrap_intervals,
    rouge_l_f1,
    score_pair,
    token_prf,
)


def test_normalization_collapses_whitespace_but_preserves_case():
    assert normalize_text("  Fix   parser\n") == "Fix parser"
    assert score_pair("Fix parser", "fix parser")["exact_match"] == 0.0


def test_token_prf_uses_multiset_counts():
    result = token_prf("fix fix parser", "fix parser parser")
    assert result == {
        "precision": pytest.approx(2 / 3),
        "recall": pytest.approx(2 / 3),
        "f1": pytest.approx(2 / 3),
    }


def test_rouge_l_is_one_for_identical_words_and_zero_for_disjoint_words():
    assert rouge_l_f1("fix parser", "fix parser") == 1.0
    assert rouge_l_f1("fix parser", "add tests") == 0.0


def test_aggregate_scores_returns_corpus_and_macro_metrics():
    result = aggregate_scores(["fix parser", "add tests"], ["fix parser", "add docs"])
    assert result["examples"] == 2
    assert result["exact_match"] == 0.5
    assert 0 <= result["sacrebleu"] <= 100
    assert len(result["per_example"]) == 2
    assert "sacrebleu_signature" in result


def test_paired_bootstrap_is_deterministic_and_reports_candidate_delta():
    baseline = [score_pair("old", "new") for _ in range(5)]
    candidate = [score_pair("new", "new") for _ in range(5)]
    first = paired_bootstrap_intervals(candidate, baseline, samples=200, seed=17)
    second = paired_bootstrap_intervals(candidate, baseline, samples=200, seed=17)
    assert first == second
    assert first["exact_match"]["mean_delta"] == 1.0
    assert first["exact_match"]["ci95_low"] == 1.0
    assert first["exact_match"]["ci95_high"] == 1.0


def test_paired_bootstrap_rejects_unpaired_inputs():
    with pytest.raises(ValueError, match="equal lengths"):
        paired_bootstrap_intervals([score_pair("a", "a")], [], samples=10)
