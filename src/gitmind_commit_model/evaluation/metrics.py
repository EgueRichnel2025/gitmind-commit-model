"""Metrics and paired uncertainty estimates for commit-message generation."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from typing import Any

_WORD_TOKENS = re.compile(r"\w+|[^\w\s]", flags=re.UNICODE)
_ROUGE_TOKENS = re.compile(r"\w+", flags=re.UNICODE)
_WHITESPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Trim and collapse whitespace without changing case or punctuation."""
    return _WHITESPACE.sub(" ", text).strip()


def _tokens(text: str) -> list[str]:
    return [token.casefold() for token in _WORD_TOKENS.findall(text)]


def _rouge_tokens(text: str) -> list[str]:
    return [token.casefold() for token in _ROUGE_TOKENS.findall(text)]


def token_prf(prediction: str, reference: str) -> dict[str, float]:
    """Multiset token precision/recall/F1 for one prediction/reference pair."""
    predicted = Counter(_tokens(prediction))
    expected = Counter(_tokens(reference))
    overlap = sum((predicted & expected).values())
    predicted_count = sum(predicted.values())
    expected_count = sum(expected.values())
    precision = overlap / predicted_count if predicted_count else float(not expected_count)
    recall = overlap / expected_count if expected_count else float(not predicted_count)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def rouge_l_f1(prediction: str, reference: str) -> float:
    """ROUGE-L F1 over case-folded word tokens (punctuation excluded)."""
    predicted = _rouge_tokens(prediction)
    expected = _rouge_tokens(reference)
    if not predicted or not expected:
        return float(not predicted and not expected)
    # One-row dynamic programming keeps memory bounded by the reference length.
    previous = [0] * (len(expected) + 1)
    for token in predicted:
        current = [0]
        for column, other in enumerate(expected, start=1):
            if token == other:
                current.append(previous[column - 1] + 1)
            else:
                current.append(max(previous[column], current[column - 1]))
        previous = current
    lcs = previous[-1]
    precision = lcs / len(predicted)
    recall = lcs / len(expected)
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def score_pair(prediction: str, reference: str) -> dict[str, float]:
    token_scores = token_prf(prediction, reference)
    return {
        "exact_match": float(normalize_text(prediction) == normalize_text(reference)),
        "token_precision": token_scores["precision"],
        "token_recall": token_scores["recall"],
        "token_f1": token_scores["f1"],
        "rouge_l_f1": rouge_l_f1(prediction, reference),
    }


def aggregate_scores(predictions: Sequence[str], references: Sequence[str]) -> dict[str, Any]:
    """Aggregate lexical metrics and corpus SacreBLEU for aligned strings."""
    if len(predictions) != len(references) or not predictions:
        raise ValueError("Predictions and references must be non-empty and aligned.")
    per_example = [score_pair(pred, ref) for pred, ref in zip(predictions, references, strict=True)]
    total_overlap = 0
    total_predicted = 0
    total_reference = 0
    for pred, ref in zip(predictions, references, strict=True):
        predicted = Counter(_tokens(pred))
        expected = Counter(_tokens(ref))
        total_overlap += sum((predicted & expected).values())
        total_predicted += sum(predicted.values())
        total_reference += sum(expected.values())
    micro_precision = (
        total_overlap / total_predicted if total_predicted else float(not total_reference)
    )
    micro_recall = (
        total_overlap / total_reference if total_reference else float(not total_predicted)
    )
    micro_f1 = (
        2 * micro_precision * micro_recall / (micro_precision + micro_recall)
        if micro_precision + micro_recall
        else 0.0
    )
    try:
        import sacrebleu
    except ImportError as exc:  # pragma: no cover - dependency is in the experiment extra
        raise RuntimeError("SacreBLEU is required; install the 'experiment' dependencies.") from exc
    bleu_metric = sacrebleu.metrics.BLEU()
    bleu = bleu_metric.corpus_score(list(predictions), [list(references)])
    return {
        "examples": len(predictions),
        "exact_match": sum(item["exact_match"] for item in per_example) / len(per_example),
        "token_precision_micro": micro_precision,
        "token_recall_micro": micro_recall,
        "token_f1_micro": micro_f1,
        "token_precision_macro": sum(item["token_precision"] for item in per_example)
        / len(per_example),
        "token_recall_macro": sum(item["token_recall"] for item in per_example) / len(per_example),
        "token_f1_macro": sum(item["token_f1"] for item in per_example) / len(per_example),
        "rouge_l_f1_macro": sum(item["rouge_l_f1"] for item in per_example) / len(per_example),
        "sacrebleu": bleu.score,
        "sacrebleu_signature": str(bleu_metric.get_signature()),
        "per_example": per_example,
    }


def paired_bootstrap_intervals(
    candidate_scores: Sequence[dict[str, float]],
    baseline_scores: Sequence[dict[str, float]],
    *,
    samples: int = 10_000,
    seed: int = 20261130,
) -> dict[str, dict[str, float]]:
    """Percentile 95% CIs for candidate-minus-baseline paired per-example deltas."""
    if len(candidate_scores) != len(baseline_scores) or not candidate_scores:
        raise ValueError("Paired score arrays must be non-empty and have equal lengths.")
    if samples < 1:
        raise ValueError("Bootstrap samples must be positive.")
    import numpy as np

    rng = np.random.default_rng(seed)
    count = len(candidate_scores)
    sampled = rng.integers(0, count, size=(samples, count))
    result: dict[str, dict[str, float]] = {}
    for metric in ("exact_match", "token_f1", "rouge_l_f1"):
        delta = np.asarray(
            [
                candidate[metric] - baseline[metric]
                for candidate, baseline in zip(candidate_scores, baseline_scores, strict=True)
            ],
            dtype=float,
        )
        means = delta[sampled].mean(axis=1)
        result[metric] = {
            "mean_delta": float(delta.mean()),
            "ci95_low": float(np.quantile(means, 0.025)),
            "ci95_high": float(np.quantile(means, 0.975)),
            "bootstrap_samples": samples,
            "seed": seed,
        }
    return result
