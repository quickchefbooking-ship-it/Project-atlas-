import json
from pathlib import Path

import pytest

from atlas_engine.learning_evaluation import score_case, score_dataset


FIXTURE = Path(__file__).parent / "fixtures" / "professor_learning_evaluation_cases_v1.json"


def load_dataset():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fixture_has_unique_ids_and_expected_categories():
    dataset = load_dataset()
    ids = [case["id"] for case in dataset["cases"]]
    assert len(ids) == len(set(ids))
    assert len(ids) == 9
    assert dataset["status"] == "synthetic_acceptance_cases_not_production_evidence"


def test_relevant_retrieval_scores_perfectly():
    case = load_dataset()["cases"][0]
    result = score_case(case, ["mem-approved-format"])
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0
    assert result["reciprocal_rank"] == 1.0
    assert result["passed"] is True


def test_pending_memory_leak_fails_even_when_no_memory_is_expected():
    case = next(c for c in load_dataset()["cases"] if c["id"] == "pending-memory-negative-control")
    result = score_case(case, ["mem-pending-secret-like"])
    assert result["forbidden_ids_found"] == ["mem-pending-secret-like"]
    assert result["passed"] is False


def test_missing_expected_memory_fails():
    case = load_dataset()["cases"][0]
    result = score_case(case, [])
    assert result["recall"] == 0.0
    assert result["passed"] is False


def test_empty_expected_and_empty_retrieval_is_a_valid_negative_control():
    case = next(c for c in load_dataset()["cases"] if c["id"] == "ambiguous-query")
    result = score_case(case, [])
    assert result["passed"] is True


def test_dataset_report_is_explicitly_not_production_evidence():
    dataset = load_dataset()
    results = {case["id"]: case["expected_memory_ids"] for case in dataset["cases"]}
    report = score_dataset(dataset, results)
    assert report["case_count"] == 9
    assert report["evaluated_count"] == 9
    assert report["forbidden_leak_count"] == 0
    assert report["evidence_status"] == "scoring_only_not_production_learning_evidence"


def test_unknown_result_case_is_rejected():
    with pytest.raises(ValueError, match="unknown case ids"):
        score_dataset(load_dataset(), {"not-a-real-case": []})


def test_duplicate_case_ids_are_rejected():
    dataset = load_dataset()
    dataset["cases"].append(dict(dataset["cases"][0]))
    with pytest.raises(ValueError, match="unique"):
        score_dataset(dataset, {})
