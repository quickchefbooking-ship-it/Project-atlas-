"""Checkpoint 3: learning-to-department loop, real local model (£0).

Same boss, same delegation, same model: baseline brief (no approved lesson)
vs learned brief (one owner-approved lesson retrieved from trusted memory).
Transparent keyword rubric. Local Ollama only; draft-for-review output,
no execution, no external actions.
"""
import json
import sqlite3
import sys
import time

sys.path.insert(0, ".")
from atlas_engine.capability_registry import CapabilityRegistry
from atlas_engine.department_leadership import (
    DepartmentBossDefinition,
    DepartmentBossRegistry,
)
from atlas_engine.department_reasoning import DepartmentBossReasoningService
from atlas_engine.department_registry import DepartmentDefinition, DepartmentRegistry
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.openai_compatible_provider import (
    OpenAICompatibleConfig,
    OpenAICompatibleConversationProvider,
)
from atlas_engine.tenant_department_delegations import (
    TenantDepartmentDelegationRepository,
    initialize_department_delegation_schema,
)
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5:1.5b"
CHECKS = ["allergen", "63", "danger zone", "probe", "2 hour"]

principal = RequestPrincipal(
    "https://issuer.example", "owner-1", "tenant-a", True,
    frozenset({
        "professor:chat", "professor:delegate", "hospitality:read",
        "memory:read", "memory:propose", "memory:approve",
    }),
)
departments = DepartmentRegistry(
    [DepartmentDefinition(
        module_id="hospitality", display_name="Hospitality",
        owner="Hospitality", lifecycle_state="active",
        required_scopes=("hospitality:read",),
    )],
    CapabilityRegistry(),
)
bosses = DepartmentBossRegistry(
    [DepartmentBossDefinition(
        boss_id="quickchef-boss", department_id="hospitality",
        title="Head of QuickChef Operations",
        mandate="Chef onboarding, booking operations and service quality.",
        permitted_work_types=("service-report",),
    )],
    departments,
)

# Full provenance chain in one isolated database: lesson proposed, owner
# approves into trusted memory, delegation persisted, memory retrieved.
db = sqlite3.connect(":memory:")
db.row_factory = sqlite3.Row
initialize_department_delegation_schema(db)
initialize_tenant_memory_schema(db)
memory = TenantProfessorMemoryRepository(db, principal)
memory.propose(
    "lesson-food-safety-1", category="lesson", title="Hot buffet safety",
    content=(
        "For hot buffet plans always include allergen cross-contact check, "
        "hot holding above 63C, danger zone 5C to 63C, and a probe "
        "thermometer check every 2 hours."
    ),
)
memory.decide(
    "lesson-food-safety-1", decision="approved",
    rationale="Owner explicitly accepts this lesson.",
)
order = bosses.delegate(
    principal=principal, enabled_department_ids=("hospitality",),
    department_id="hospitality",
    task="Plan a safe hot buffet service for 50 people at a school.",
    desired_outcome="A reviewable hot buffet service plan",
    priority="normal", work_type="service-report",
)
delegation = TenantDepartmentDelegationRepository(db, principal).create(order)
approved = memory.retrieve(
    delegation["task"] + " " + delegation["desired_outcome"], limit=5
)
print("retrieved approved lessons:", [r["proposal_id"] for r in approved], flush=True)

provider = OpenAICompatibleConversationProvider(OpenAICompatibleConfig(
    endpoint_url="http://127.0.0.1:11434/v1/chat/completions",
    model=MODEL, timeout_seconds=60, max_response_chars=12000,
    temperature=0, seed=42, max_tokens=384,
))
service = DepartmentBossReasoningService(provider)
boss = bosses.get("quickchef-boss")

results = []
for condition, lessons in (("baseline", ()), ("learned", approved)):
    t0 = time.time()
    try:
        brief = service.prepare_brief(
            boss=boss, delegation=delegation, approved_memory=lessons,
        )
        hits = [c for c in CHECKS if c in brief.text.casefold()]
        row = {
            "condition": condition, "score": len(hits), "max": len(CHECKS),
            "hits": hits, "status": brief.status,
            "lesson_provenance": list(brief.lesson_provenance),
            "execution_enabled": brief.execution_enabled,
            "seconds": round(time.time() - t0, 1), "text": brief.text[:2000],
        }
    except Exception as exc:  # honest error row, never a silent pass
        row = {"condition": condition, "score": 0, "max": len(CHECKS),
               "error": str(exc)[:300], "seconds": round(time.time() - t0, 1)}
    results.append(row)
    print(json.dumps({k: row[k] for k in row if k != "text"}), flush=True)

print(json.dumps({"model": MODEL, "results": results}, indent=2))
