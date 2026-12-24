"""Matched baseline/approved-memory evaluation harness.

This test proves that the real reasoning pipeline passes approved memory to an
injected provider and records a rubric comparison. The fixture is deterministic:
it validates the evaluation mechanism, not real model learning or production
answer-quality improvement.
"""
import json

from atlas_engine.cognitive_kernel import CognitiveRequest
from atlas_engine.conversation_contract import ConversationOutput
from atlas_engine.professor_reasoning_pipeline import ProfessorReasoningPipeline


class MemoryAwareFixtureProvider:
    name = "learning-evaluation-fixture"

    def __init__(self):
        self.calls = []

    def respond(self, conversation):
        self.calls.append(conversation)
        if len(self.calls) % 2 == 1:
            text = json.dumps({"steps": [
                {"step_id": "identify", "objective": "Identify the task"},
                {"step_id": "answer", "objective": "Explain a safe software modification and how to verify it using ordered steps", "depends_on": ["identify"]},
            ]})
        else:
            prompt = conversation.messages[0].content
            if "Give the answer as three numbered steps" in prompt:
                text = (
                    "Explain a safe software modification and how to verify it: "
                    "1. Inspect the current state. "
                    "2. Make the smallest safe change. "
                    "3. Run the tests and report the result."
                )
            else:
                text = "Explain a safe software modification and how to verify it by inspecting the current state."
        return ConversationOutput(text=text, provider="fixture", model="fixture-v1")


def _rubric_score(answer):
    """Small transparent checklist; not a semantic or financial-performance metric."""
    checks = (
        "1." in answer,
        "2." in answer,
        "3." in answer,
        "inspect" in answer.casefold(),
        "tests" in answer.casefold(),
        "result" in answer.casefold(),
    )
    return sum(checks)


def test_approved_memory_improves_matched_fixture_answer_under_explicit_rubric():
    task = "Explain a safe software modification and how to verify it."
    provider = MemoryAwareFixtureProvider()
    pipeline = ProfessorReasoningPipeline(provider)

    baseline = pipeline.run(
        CognitiveRequest(task=task),
        retrieve_evidence=False,
    )
    learned = pipeline.run(
        CognitiveRequest(task=task),
        retrieve_evidence=False,
        approved_memory=({
            "proposal_id": "approved-test-memory-001",
            "category": "response_preference",
            "title": "Preferred implementation format",
            "content": "Give the answer as three numbered steps.",
            "matched_terms": ["answer", "numbered", "steps"],
            "matched_fields": ["content"],
        },),
    )

    assert baseline.status == "ready"
    assert learned.status == "ready"
    baseline_score = _rubric_score(baseline.answer)
    learned_score = _rubric_score(learned.answer)
    assert learned_score > baseline_score
    assert learned.memory_proposal_ids == ("approved-test-memory-001",)
    assert len(provider.calls) == 4
    assert all(
        "Give the answer as three numbered steps." in call.messages[0].content
        for call in provider.calls[2:]
    )
