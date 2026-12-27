# Checkpoint 3 — Learning-to-department loop (25 Dec 2026)

## Gap found
Department bosses (`department_reasoning.py`, delegation brief endpoint)
received no approved lessons and briefs carried no provenance. Learning
(Checkpoint 2) stopped at the Professor; it never reached a department.

## What was built
- `DepartmentBossReasoningService.prepare_brief(..., approved_memory=())`:
  bounded (max 5), shape-validated approved-lesson records are injected as
  owner-approved requirements, distinct from the untrusted task text.
  Malformed, duplicate or unbounded records are rejected.
- Brief contract: begin with the approved-lesson requirements (concrete
  numbers/thresholds/intervals, cited by proposal ID), recommended plan
  first, then assumptions/risks/blockers. Draft-for-review only;
  execution and external actions remain disabled.
- Deterministic conflict enforcement reused from Checkpoint 2: conflicting
  approved lessons are flagged in the brief, never silently chosen.
- `POST /professor/delegations/{id}/brief` retrieves owner-approved,
  unexpired trusted memory for the delegation task/outcome, but only when
  the verified principal holds `memory:read`; without that scope the brief
  stays lesson-free rather than widening access. Response now includes
  `lesson_provenance` (proposal IDs) and `memory_conflicts`.
- Pending/unapproved memory cannot reach a department: retrieval only
  returns approved records, proven by test with a pending lesson present.

## Real-model evidence (£0, local Ollama qwen2.5:1.5b, temp 0, seed 42)
`scripts/professor_department_learning_eval.py` runs the full chain in one
isolated database: lesson proposed → owner approves into trusted memory →
delegation persisted → memory retrieved → department brief. Same boss,
task and model, baseline vs learned, 5-check food-safety rubric:

- Attempt 1 (lesson injected, old analysis-first format): 0/5 → 1/5.
  The lesson was diluted by assumptions/risks sections and truncation.
- Attempt 2 (explicit-requirements instruction): 0/5 → 2/5.
- Attempt 3 (lesson-requirements-first brief contract): **0/5 → 5/5**,
  provenance `["lesson-food-safety-1"]`, status `draft_for_review`,
  execution disabled. Learned brief states allergen cross-contact check,
  hot holding above 63C, danger zone 5C to 63C, probe thermometer and
  2-hour checks; baseline states none of them.

Honest limits: one task, one repeat, keyword rubric overlapping the lesson
by design. This proves an approved lesson now reaches a department and
changes its draft plan with provenance — not general intelligence, and not
autonomous execution. Human review remains required.

## Tests
`tests/test_department_learning_loop.py` (5 tests): injection + provenance,
conflict flagging, malformed/unbounded rejection, endpoint retrieves only
owner-approved lessons (pending excluded), no-`memory:read` stays
lesson-free.

## Not done / approvals
Draft PR only. No merge to main, no deploy, no live trading, £0.
Next: Checkpoint 4 operational readiness (free hosting, worker/scheduler,
health/logs/backups) still needs its own approval decisions.
