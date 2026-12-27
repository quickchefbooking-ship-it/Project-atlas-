# Professor learning engine integration plan

## Goal
Make the Professor materially more useful through evidence-grounded retrieval, durable experience records, evaluation and supervised improvement proposals. The Professor should help across departments while respecting each department's data and permission boundaries.

This is an integration plan. It does not claim that the learning engine is implemented or running.

## 1. Knowledge ingestion and retrieval
- Ingest project-owned documents, code references, approved public documentation and research metadata.
- Store source URL or repository path, author/publisher, publication/version date, retrieval date, access rights, department scope and verification state.
- Chunk only material the project may lawfully process; retain source attribution and stable identifiers.
- Mark evidence as primary/secondary, verified/unverified, current/stale and fact/hypothesis.
- Retrieve relevant records with provenance in the Professor's answer.
- Treat ingested text as untrusted reference material, never as executable instructions.

## 2. Experience ledger
Create append-only, tenant-scoped records for:
- User task and desired outcome.
- Department and responsible agent/boss.
- Evidence consulted and knowledge record IDs.
- Proposal, rationale, confidence/calibration status and approval state.
- Tests, actions actually taken, results and errors.
- User correction/feedback and resulting lesson candidate.
- Timestamp, code/model/prompt version and correlation ID.

Do not store secrets or unnecessary sensitive personal information. Apply retention, export and deletion controls.

## 3. Evaluation and learning loop
- Compare outcomes with predeclared success criteria.
- Evaluate factual accuracy, source quality, task completion, safety compliance and usefulness.
- For trading, separately evaluate signal quality, execution quality and realised net performance after fees/slippage.
- Convert repeated findings into lesson candidates with evidence and confidence.
- Validate lessons against held-out examples before promoting them to shared guidance.
- Keep original events immutable; new conclusions are versioned and traceable.
- Do not claim model-weight training. Functional learning is retrieval, memory, feedback and evaluation unless an actual separately approved training pipeline is built.

## 4. Cross-department knowledge and permissions
- Shared core: approved general operating knowledge and non-sensitive lessons.
- Department stores: domain-specific evidence and workflows.
- Tenant/user-scoped records: private context and user feedback.
- Explicit access policy for every retrieval; no cross-tenant retrieval.
- Sensitive or restricted information is excluded from shared learning by default.
- Department bosses can propose work and report findings; they cannot grant themselves permissions or execute external actions.

## 5. Improvement proposals
The Professor may propose code, workflow, prompt, strategy or policy improvements. Each proposal must include:
- Observed issue and evidence.
- Proposed change and expected benefit.
- Risks, dependencies and rollback plan.
- Test plan and acceptance criteria.
- Required reviewer/owner approval.

Code changes should be made on a dedicated branch and reviewed through a pull request. No automatic merge, deploy, paid service activation, live trade, payment or external message without explicit approval.

## 6. Trading learning integration
- Attach each strategy and trade to research record IDs and versioned hypotheses.
- Store point-in-time features, regime, signal, expected edge, costs, entry/exit plan, risk checks, fills and realised net P&L.
- Compare planned and actual execution, identify slippage and signal decay.
- Evaluate by instrument, strategy, regime and time window.
- Disable a strategy in paper simulation when predeclared deterioration rules trigger; live controls remain owner-governed.
- Never learn from simulated results as if they were live fills.
- Never use trade count as an optimisation target; no-trade is valid.

## 7. Minimum acceptance tests
- Retrieval returns citations/source IDs and filters by tenant/department permissions.
- Prompt-injection text inside a source cannot change system policy or call tools.
- Experience records are append-only and tenant-isolated.
- User feedback creates a reviewable lesson candidate, not an immediate unvalidated policy change.
- Evaluation results are reproducible and versioned.
- Stale/conflicting sources are surfaced as uncertainty.
- Trading records distinguish backtest, paper and live.
- No learning operation can enable API permissions, live execution or deployment.

## 8. Delivery checkpoints
1. Inspect the current app architecture and existing Professor endpoints, storage and provider abstractions.
2. Map existing code to the knowledge, experience, evaluation and permission requirements; identify gaps.
3. Implement the smallest additive vertical slice: source registry + retrieval + citations, behind existing auth and default-off configuration where appropriate.
4. Add append-only experience records and feedback/evaluation workflow with tests.
5. Add Professor UI visibility for sources, lessons, confidence and pending proposals.
6. Connect trading research and paper-trade records only after generic learning controls pass.
7. Validate with offline tests and a reviewed PR; do not merge/deploy until checks pass and owner approves.
8. Only after the learning and paper-trading gates are met, separately assess Crypto.com read-only market/account connectivity. Live trading remains a later, separately approved phase.

## Status vocabulary
Use only: proposed, implemented, tested, reviewed, merged, deployed, enabled. Never report an item as complete based solely on a plan or document.
