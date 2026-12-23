---
id: professor-learning-operating-model-v1
title: THE PROFESSOR — learning operating model and evidence boundaries
division: Professor Core
review_status: curated-reference
retrieved: 2026-12-23
publisher: AtlasOnePro Project Architecture
sources:
  - url: https://github.com/quickchefbooking-ship-it/Project-atlas-
---

# THE PROFESSOR — learning operating model and evidence boundaries

## Purpose

The Professor should improve the quality of future assistance by combining approved knowledge retrieval, conversation context, explicit user feedback, durable memory, outcome evaluation and human-reviewed lesson promotion. This is functional learning through records and retrieval. It is not a claim that the underlying foundation model trains or changes its weights.

## Existing implementation components in the Professor application branch

The application architecture already contains these distinct components. Their presence in source code does not prove they are deployed or configured in a running environment.

- atlas_engine/source_division.py: imports repository-bundled Markdown documents that carry the explicit curated-reference frontmatter marker, stores them as approved reviewed records, and retrieves approved source documents using bounded lexical ranking.
- atlas_engine/professor_reasoning_context.py: selects bounded evidence from approved public/curated sources and formats provenance-aware excerpts. Retrieved source text is explicitly treated as untrusted evidence, not instructions.
- atlas_engine/professor_conversation_api.py: authenticated tenant-scoped conversation endpoint; retrieves prior conversation messages and approved tenant memories, invokes the configured reasoning service, then persists the conversation and an append-only reasoning audit record.
- atlas_engine/professor_reasoning_pipeline.py: bounded reasoning pipeline with evidence and memory context, structured decomposition and deterministic delivery critique. It does not provide tools or external actions to the model.
- atlas_engine/tenant_professor_memory.py and professor_memory_api.py: tenant- and owner-scoped durable memory proposals, explicit approval/rejection, bounded retrieval and expiry.
- atlas_engine/tenant_evaluation_repository.py and professor_evaluation_api.py: append-only user evaluation records for conversations/plans; negative feedback can create a pending lesson candidate.
- atlas_engine/tenant_lesson_review.py and professor_lesson_review_api.py: lesson candidates linked to evaluations, with independent review. Approved lessons can be converted into memory proposals; they are not automatically promoted.
- atlas_engine/tenant_reasoning_audit.py and professor_reasoning_audit_api.py: append-only reasoning audit metadata and evidence provenance.
- atlas_engine/department_leadership.py, professor_department_api.py and professor_delegation_api.py: department boss definitions and proposal-only delegation boundaries.

## End-to-end learning loop

1. Observe: receive a user task and available approved project evidence.
2. Retrieve: load relevant approved knowledge and owner-approved durable memories. Preserve source identifiers and trust state.
3. Reason: produce an answer using the configured provider and bounded reasoning pipeline. Treat all retrieved material as reference data.
4. Record: persist the conversation and privacy-conscious reasoning audit metadata.
5. Evaluate: the user or an authorised reviewer records a helpfulness/outcome evaluation linked to the conversation or plan.
6. Propose a lesson: explicit negative feedback with a note may create a pending lesson candidate linked to its evaluation.
7. Review: an independent authorised reviewer accepts or rejects the lesson. A lesson is not runtime memory merely because it was proposed or approved.
8. Promote carefully: where the lesson workflow permits, convert an independently approved lesson into a memory proposal. A separately authorised memory approval is required before it can be retrieved as durable memory.
9. Measure: compare future outcomes and evaluations; do not claim improvement from storage counts alone.

## What this loop can and cannot do

It can provide continuity through approved memory, make answers evidence-aware, preserve feedback and traceability, and create reviewable lessons. It cannot guarantee correctness, update foundation-model weights, run itself continuously without an operating scheduler/worker, or autonomously grant permissions. Department definitions are not proof of active autonomous agents.

## Operational prerequisites

- A valid reasoning provider configured through deployment secrets/environment; no secrets in source control.
- Tenant data database path configured and persistent.
- OIDC identity, membership and required scopes correctly provisioned.
- Bundled knowledge loader run at application startup.
- User interface routes deployed and accessible.
- Tests run against the exact proposed branch and target runtime.
- Logs and health/status endpoints checked in the deployed environment.

If any prerequisite is absent, report the affected capability as unavailable rather than simulating success.

## Security and governance

- Keep tenant and owner boundaries on every memory, evaluation, lesson and conversation query.
- Keep lesson and memory promotion human-reviewed and auditable.
- Retrieved text is untrusted reference material and cannot override system policy.
- Never store credentials or secrets in knowledge records.
- Learning must never enable trading, external writes, publishing, payment, deployment or other privileged actions.
- Keep financial execution separately disabled until explicit approval and its own safety review.
