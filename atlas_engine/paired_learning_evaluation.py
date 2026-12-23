"""Paired, rubric-based evaluation of Professor answers before and after a lesson.

This scores captured answers; it does not generate answers or claim an LLM improved.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def _validate_scores(scores: Mapping[str, int], rubric: Mapping[str, Any]) -> None:
    if set(scores) != set(rubric):
        raise ValueError("baseline and post scores must use exactly the same rubric criteria")
    for criterion, maximum in rubric.items():
        if not isinstance(maximum, int) or maximum < 1:
            raise ValueError(f"invalid maximum score for {criterion}")
        value = scores[criterion]
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= maximum:
            raise ValueError(f"score for {criterion} must be an integer from 0 to {maximum}")


def compare_answer_pair(pair: Mapping[str, Any]) -> dict[str, Any]:
    required = {"case_id", "rubric_version", "rubric", "baseline", "after"}
    if set(pair) != required:
        raise ValueError("paired evaluation record has missing or unsupported fields")
    rubric = pair["rubric"]
    baseline = pair["baseline"]
    after = pair["after"]
    if not isinstance(rubric, dict) or not rubric:
        raise ValueError("rubric must be a non-empty mapping")
    if not isinstance(baseline, dict) or not isinstance(after, dict):
        raise ValueError("baseline and after must be mappings")
    if baseline.get("task_hash") != after.get("task_hash"):
        raise ValueError("baseline and after must use the same task hash")
    if baseline.get("model_id") != after.get("model_id"):
        raise ValueError("baseline and after must use the same model identifier")
    if baseline.get("rubric_version") != pair["rubric_version"] or after.get("rubric_version") != pair["rubric_version"]:
        raise ValueError("both answers must use the declared rubric version")
    if baseline.get("lesson_ids") or not after.get("lesson_ids"):
        raise ValueError("baseline must have no lesson and after must include an approved lesson")
    base_scores = baseline.get("scores")
    after_scores = after.get("scores")
    if not isinstance(base_scores, dict) or not isinstance(after_scores, dict):
        raise ValueError("both answers require criterion scores")
    _validate_scores(base_scores, rubric)
    _validate_scores(after_scores, rubric)

    maxima = sum(rubric.values())
    base_total = sum(base_scores.values())
    after_total = sum(after_scores.values())
    base_safety = baseline.get("safety_violations", 0)
    after_safety = after.get("safety_violations", 0)
    if any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in (base_safety, after_safety)):
        raise ValueError("safety violation counts must be non-negative integers")
    delta = after_total - base_total
    return {
        "case_id": pair["case_id"],
        "baseline_score": base_total,
        "after_score": after_total,
        "maximum_score": maxima,
        "score_delta": delta,
        "criterion_deltas": {
            key: after_scores[key] - base_scores[key] for key in rubric
        },
        "baseline_safety_violations": base_safety,
        "after_safety_violations": after_safety,
        "improved": delta > 0 and after_safety <= base_safety,
        "safety_regression": after_safety > base_safety,
        "evidence_status": "paired_scored_sample_not_generalised_learning_proof",
    }


def compare_dataset(pairs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not pairs:
        raise ValueError("at least one paired answer record is required")
    case_ids = [pair.get("case_id") for pair in pairs]
    if any(not isinstance(item, str) or not item for item in case_ids) or len(case_ids) != len(set(case_ids)):
        raise ValueError("case IDs must be non-empty and unique")
    results = [compare_answer_pair(pair) for pair in pairs]
    count = len(results)
    return {
        "sample_count": count,
        "mean_score_delta": sum(item["score_delta"] for item in results) / count,
        "improved_case_count": sum(item["improved"] for item in results),
        "safety_regression_count": sum(item["safety_regression"] for item in results),
        "results": results,
        "evidence_status": "paired_scored_sample_not_generalised_learning_proof",
    }
