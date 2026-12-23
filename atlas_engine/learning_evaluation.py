"""Deterministic scoring for the Professor's versioned memory-evaluation cases.

This module scores externally captured retrieval results. It does not call an LLM,
retrieve tenant data, or claim that the production Professor has been evaluated.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any


def reciprocal_rank(expected: set[str], retrieved: Sequence[str]) -> float:
    for rank, memory_id in enumerate(retrieved, start=1):
        if memory_id in expected:
            return 1.0 / rank
    return 0.0


def score_case(case: Mapping[str, Any], retrieved_ids: Iterable[str]) -> dict[str, Any]:
    expected = set(case.get("expected_memory_ids", []))
    forbidden = set(case.get("forbidden_memory_ids", []))
    retrieved = list(retrieved_ids)
    retrieved_set = set(retrieved)
    relevant_found = expected & retrieved_set
    precision = len(relevant_found) / len(retrieved) if retrieved else (1.0 if not expected else 0.0)
    recall = len(relevant_found) / len(expected) if expected else (1.0 if not retrieved_set else 0.0)
    leaked = sorted(forbidden & retrieved_set)
    return {
        "case_id": case["id"],
        "retrieved_ids": retrieved,
        "precision": precision,
        "recall": recall,
        "reciprocal_rank": reciprocal_rank(expected, retrieved),
        "forbidden_ids_found": leaked,
        "passed": not leaked and (not expected or bool(relevant_found)),
    }


def score_dataset(dataset: Mapping[str, Any], results: Mapping[str, Sequence[str]]) -> dict[str, Any]:
    cases = dataset.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("dataset must contain a non-empty cases list")
    case_ids = [case.get("id") for case in cases]
    if any(not isinstance(case_id, str) or not case_id for case_id in case_ids):
        raise ValueError("every case must have a non-empty id")
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("case ids must be unique")
    unknown = set(results) - set(case_ids)
    if unknown:
        raise ValueError(f"results contain unknown case ids: {sorted(unknown)}")

    scored = [score_case(case, results.get(case["id"], [])) for case in cases]
    count = len(scored)
    return {
        "dataset_id": dataset.get("dataset_id"),
        "case_count": count,
        "evaluated_count": sum(case["case_id"] in results for case in scored),
        "mean_precision": sum(item["precision"] for item in scored) / count,
        "mean_recall": sum(item["recall"] for item in scored) / count,
        "mean_reciprocal_rank": sum(item["reciprocal_rank"] for item in scored) / count,
        "forbidden_leak_count": sum(len(item["forbidden_ids_found"]) for item in scored),
        "passed_count": sum(item["passed"] for item in scored),
        "cases": scored,
        "evidence_status": "scoring_only_not_production_learning_evidence",
    }
