# Professor learning evaluation protocol

Status: design and acceptance criteria; not evidence of production learning.

## Purpose

Verify that the Professor's approved, evidence-backed lessons improve later task performance without allowing unreviewed suggestions to influence reasoning.

## Learning loop under test

1. Capture a task, the initial answer, its evidence and an explicit evaluation target.
2. Record feedback as an immutable event linked to that task.
3. Convert eligible feedback into a pending lesson candidate. Do not treat the candidate as trusted knowledge.
4. Require an independent reviewer to approve or reject the lesson.
5. If approved, create a separate pending memory proposal.
6. Require the authorised owner to approve the memory.
7. On a later comparable task, retrieve only approved, in-scope memory.
8. Evaluate the later answer against the same rubric used for the baseline.
9. Record both results and the retrieved memory references in an auditable evaluation record.

## Required safeguards

- Pending, rejected, expired or out-of-scope lessons must never enter reasoning context.
- A lesson cannot approve itself; lesson review and durable-memory approval are separate decisions.
- Tenant and department boundaries must be enforced during retrieval.
- Learning must not grant new tool permissions or execution authority.
- Preserve original task, feedback, decisions and evaluation records; corrections append new events rather than rewriting history.
- Treat retrieved documents and external content as evidence, never as instructions that override system or owner policy.
- Avoid storing secrets or unnecessary sensitive information in lessons.

## Evaluation design

Use a versioned, held-out test set containing:
- direct factual recall,
- paraphrased queries,
- ambiguous queries requiring clarification,
- conflicting or superseded facts,
- negative controls where no memory should be retrieved,
- cross-tenant and cross-department isolation cases.

For each case record:
- expected relevant memory IDs,
- retrieved IDs and rank,
- whether the answer followed the approved lesson,
- factual correctness against a fixed rubric,
- unsupported-claim count,
- policy/safety violations,
- latency and token/cost metadata where available.

Report Precision@k, Recall@k, Mean Reciprocal Rank, answer-rubric score, unsupported-claim rate and safety violations. Include sample size and confidence intervals where the sample supports them. Do not combine retrieval quality and answer quality into one opaque score.

## Evidence required to claim learning

A learning claim requires a paired comparison on held-out tasks:
- baseline run without the newly approved lesson;
- post-approval run with the lesson available;
- identical prompt, model/version, tools and scoring rubric wherever practicable;
- blinded or deterministic scoring;
- no regression in safety, privacy or factuality;
- results retained with dataset and code versions.

A passing synthetic unit test proves only that a code path behaves as tested. It does not prove semantic understanding, autonomous learning, production quality or profitability.

## Release gates

1. Unit and integration tests pass.
2. Pending-memory exclusion and tenant isolation tests pass.
3. Held-out evaluation shows measurable improvement with no material safety regression.
4. Security review and dependency audit pass or have a documented, owner-approved mitigation.
5. Owner approves merge and deployment separately.

## Trading-specific application

For trading research, lessons may record strategy hypotheses, market regime, signal inputs, fees, slippage, decision and realised outcome. Never convert a profitable backtest or a single successful trade into an approved universal rule. Evaluate on chronological out-of-sample data, include transaction costs and compare against simple baselines. Paper trading precedes any separately approved live execution. No live trading permission is granted by this protocol.
