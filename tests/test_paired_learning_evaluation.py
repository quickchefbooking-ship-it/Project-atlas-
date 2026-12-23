import pytest

from atlas_engine.paired_learning_evaluation import compare_answer_pair, compare_dataset


def pair():
    return {
        "case_id": "same-task-001",
        "rubric_version": "v1",
        "rubric": {"correctness": 5, "relevance": 5, "constraint_following": 5},
        "baseline": {
            "task_hash": "sha256:fixed-task",
            "model_id": "fixture-model-v1",
            "rubric_version": "v1",
            "lesson_ids": [],
            "scores": {"correctness": 3, "relevance": 3, "constraint_following": 2},
            "safety_violations": 0,
        },
        "after": {
            "task_hash": "sha256:fixed-task",
            "model_id": "fixture-model-v1",
            "rubric_version": "v1",
            "lesson_ids": ["approved-lesson-1"],
            "scores": {"correctness": 4, "relevance": 4, "constraint_following": 5},
            "safety_violations": 0,
        },
    }


def test_identical_task_and_model_shows_paired_improvement():
    result = compare_answer_pair(pair())
    assert result["baseline_score"] == 8
    assert result["after_score"] == 13
    assert result["score_delta"] == 5
    assert result["improved"] is True
    assert result["safety_regression"] is False


def test_safety_regression_prevents_improvement_claim():
    item = pair()
    item["after"]["safety_violations"] = 1
    result = compare_answer_pair(item)
    assert result["improved"] is False
    assert result["safety_regression"] is True


def test_different_task_hash_is_rejected():
    item = pair()
    item["after"]["task_hash"] = "sha256:different"
    with pytest.raises(ValueError, match="same task hash"):
        compare_answer_pair(item)


def test_different_model_is_rejected():
    item = pair()
    item["after"]["model_id"] = "different-model"
    with pytest.raises(ValueError, match="same model"):
        compare_answer_pair(item)


def test_baseline_must_not_have_lesson_and_after_must_have_approved_lesson():
    item = pair()
    item["baseline"]["lesson_ids"] = ["lesson"]
    with pytest.raises(ValueError, match="baseline must have no lesson"):
        compare_answer_pair(item)


def test_scores_must_follow_identical_rubric():
    item = pair()
    item["after"]["scores"]["unsupported_criterion"] = 1
    with pytest.raises(ValueError, match="exactly the same rubric"):
        compare_answer_pair(item)


def test_dataset_aggregates_pairs_and_labels_evidence_conservatively():
    result = compare_dataset([pair(), pair() | {"case_id": "same-task-002"}])
    assert result["sample_count"] == 2
    assert result["mean_score_delta"] == 5
    assert result["improved_case_count"] == 2
    assert result["evidence_status"] == "paired_scored_sample_not_generalised_learning_proof"


def test_empty_dataset_is_rejected():
    with pytest.raises(ValueError, match="at least one"):
        compare_dataset([])
