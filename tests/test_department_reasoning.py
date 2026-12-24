import pytest

from atlas_engine.conversation_contract import ConversationOutput
from atlas_engine.department_leadership import DepartmentBossDefinition
from atlas_engine.department_reasoning import (
    DepartmentBossReasoningService,
    DepartmentReasoningNotConfigured,
)


class FakeProvider:
    name = "test-local"

    def __init__(self):
        self.request = None

    def respond(self, conversation):
        self.request = conversation
        return ConversationOutput(
            text="Draft analysis: verify sources, identify risk, and return recommendations.",
            provider="test-local",
            model="fake-model",
        )


def test_department_reasoning_is_text_only_and_returns_review_draft():
    provider = FakeProvider()
    service = DepartmentBossReasoningService(provider)
    boss = DepartmentBossDefinition(
        boss_id="research-boss", department_id="research",
        title="Head of Research", mandate="Evidence gathering and source verification.",
        permitted_work_types=("research-brief",),
    )
    delegation = {
        "delegation_id": "delegation-1",
        "boss_id": "research-boss",
        "department_id": "research",
        "task": "Check the supplied claims",
        "desired_outcome": "Return a sourced research brief",
        "priority": "normal",
        "work_type": "research-brief",
    }
    brief = service.prepare_brief(boss=boss, delegation=delegation)
    assert brief.status == "draft_for_review"
    assert brief.execution_enabled is False
    assert brief.external_actions_enabled is False
    assert "Do not claim to have performed work" in provider.request.messages[0].content
    assert provider.request.messages[-1].role == "user"


def test_department_reasoning_fails_closed_without_a_provider():
    service = DepartmentBossReasoningService(None)
    boss = DepartmentBossDefinition(
        boss_id="research-boss", department_id="research",
        title="Head of Research", mandate="Evidence gathering.",
        permitted_work_types=("research-brief",),
    )
    with pytest.raises(DepartmentReasoningNotConfigured):
        service.prepare_brief(
            boss=boss,
            delegation={
                "delegation_id": "d1", "boss_id": "research-boss",
                "task": "Research", "desired_outcome": "Brief",
            },
        )
