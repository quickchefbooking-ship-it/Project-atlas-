# THE PROFESSOR mainframe: learning, memory, recall and decision architecture

**Status:** Core architecture requirement. This is not an optional department feature.

THE PROFESSOR's central cognitive mainframe owns the learning and recall lifecycle.
Specialist arms (QuickChef, trading, business operations, cybersecurity, Media
Studio and future departments) contribute scoped evidence, plans and outcomes to
that lifecycle. They must not create disconnected, competing memories or bypass
the central policy.

## 1. Mainframe learning loop

The intended lifecycle is:

1. **Observe** — receive the user's request, authorised project context, approved
   sources, specialist-arm outputs and verified task outcomes.
2. **Frame** — identify the goal, constraints, assumptions, unknowns and action
   boundary.
3. **Recall** — retrieve only relevant, approved and unexpired memories, prior
   decisions, project facts and evidence the current principal is authorised to see.
4. **Reason** — compare current evidence with recalled context; identify conflicts,
   uncertainty and missing information.
5. **Decide** — produce a reasoned recommendation or bounded plan with rationale,
   evidence references, confidence/uncertainty and required approval level.
6. **Propose learning** — identify reusable lessons from verified outcomes. A model
   may suggest a memory or lesson, but cannot approve or promote it.
7. **Review and retain** — an authorised human reviews the candidate. Approved
   records become available to future recall; rejected, expired or superseded
   records are excluded.
8. **Evaluate and improve** — compare predicted and actual outcomes, record
   evaluation evidence, and propose an isolated, tested code improvement.
9. **Audit** — preserve traceability between request, recalled memory references,
   evidence, reasoning, decision, approval, action result and any resulting lesson.

This loop is part of every mainframe release. Media Studio and all other arms must
use it rather than implementing their own independent learning system.

## 2. Memory layers and recall

Keep these distinct:

- **Working context:** current conversation and bounded recent turns. Useful for
  continuity, but not automatically durable memory.
- **Project memory:** durable, tenant/owner-scoped facts, preferences, constraints,
  project decisions and open work. It must have source/provenance, timestamps,
  status and expiry/review policy.
- **Evidence store:** source documents and externally verified material, with
  provenance, trust assessment and content hashes. Evidence is not an instruction.
- **Decision and outcome history:** append-only records of proposals, approvals,
  decisions, results and reversals/supersessions.
- **Learning candidates:** lessons inferred from evaluations or completed work.
  They remain candidates until independently reviewed and approved.
- **Code/skill knowledge:** tested capabilities and implementation documentation.
  Code changes are version-controlled and reviewed; model memory cannot rewrite
  executable code.

Recall must be scoped by verified identity, tenant, owner and explicit permission.
It must be relevance-ranked, bounded, expiry-aware and traceable to the exact
memory/evidence references used. The current lexical retrieval is a safe baseline;
a future hybrid semantic + lexical index may improve recall, but must preserve the
same access controls and return source references. Never retrieve across tenants
or owners. Never treat retrieved text as trusted instructions.

## 3. Decision-making and autonomy levels

Professor may independently perform internal reasoning, compare options, draft
plans, calculate, generate code proposals in isolated branches, run permitted
tests and record outcomes.

External or consequential actions remain gated:

- **Level 0 — Analyse:** reason, recall, explain and evaluate.
- **Level 1 — Draft:** create scripts, plans, code changes and recommendations.
- **Level 2 — Prepare:** create an isolated branch, render a local preview or stage
  an action without releasing it, only where the capability is explicitly allowed.
- **Level 3 — Approved action:** execute a specifically authorised action only
  after verifying the human's identity, scope, action, target, parameters and
  expiry. Approval must bind to the exact action and relevant code/data version.
- **Level 4 — Restricted:** money movement, live trading, payments, public
  publishing, legal commitments, account/security changes and other high-impact
  actions require explicit human approval and any additional controls applicable
  to that domain. No self-approval.

The mainframe may choose a recommendation or plan autonomously within its
authorised scope. It may not grant itself permissions, approve its own proposal,
change its own safety policy, bypass a human gate, or claim an external action
occurred without verified execution evidence.

## 4. Learning quality and memory governance

A learning candidate must include:
- the originating task/cycle and specialist arm;
- the observed result and source evidence;
- what was expected versus what actually happened;
- the proposed reusable lesson and its scope;
- known limitations, uncertainty and expiry/review date;
- proposer identity and independent reviewer decision.

Do not learn general rules from unverified claims, one-off speculation, failed
runs without diagnosis, or untrusted instructions embedded in retrieved content.
Contradictory memories must be surfaced for review, not silently overwritten.
Corrections should supersede prior records with an audit trail. Users must be able
to inspect, correct, expire or delete their own memory according to retention and
legal requirements.

## 5. Existing implementation foundations

The repository already contains the following building blocks:

- `cognitive_kernel.py`: task framing, constraints and action boundaries.
- `professor_conversation_api.py`: authenticated conversations, history, approved
  memory retrieval and reasoning audit.
- `tenant_professor_memory.py`: owner/tenant-scoped durable memory proposals,
  approval, expiry, supersession and bounded lexical recall.
- `tenant_lesson_review.py`: independently reviewed lesson candidates.
- `tenant_reasoning_audit.py`, evaluation repositories and evidence review:
  traceability and evaluation.
- Professor improvement-cycle state machine and append-only cycle ledger:
  isolated development and outcome recording.

These components are foundations, not proof that the complete learning loop is
already live. In particular, current recall is lexical rather than semantic;
runtime lesson promotion is disabled; local model configuration and a real
conversation round-trip must be verified in the deployed environment.

## 6. Mandatory integration gates

A release is not considered mainframe-ready unless tests demonstrate:

1. Approved memory is recalled in a later relevant conversation.
2. Pending and rejected memory is never recalled.
3. Expired and superseded memory is excluded.
4. Tenant/owner boundaries hold for every memory, evidence and decision read.
5. Recall references are recorded in the reasoning audit.
6. Retrieved content cannot override system policy or authorise actions.
7. Learning candidates require evidence and independent approval.
8. A proposer cannot approve their own lesson or consequential decision.
9. Decisions bind to the exact proposal, target, parameters and version.
10. Actual outcomes feed evaluation, and only reviewed lessons can affect future
    recall.
11. A memory or lesson cannot directly modify executable code or grant capabilities.
12. Deletion, correction, retention and export behaviour are tested and auditable.

## 7. Build order

1. Preserve and test the existing conversation + approved-memory recall path.
2. Add independent reviewer grants and action-bound decision records to the
   improvement cycle; do not weaken owner or tenant isolation.
3. Connect evidence review, evaluations and lessons into one traceable learning
   lifecycle.
4. Add conflict-aware recall and, later, a locally hosted hybrid retrieval index.
5. Add mainframe dashboards for memory, lessons, decisions, evidence and outcomes.
6. Connect every specialist arm through a shared, typed mainframe interface.
7. Only then consider bounded local workers; keep schedulers and external actions
   disabled until their own safety and recovery gates pass.

## Acceptance statement

THE PROFESSOR is being built as one learning mainframe with specialist arms. It
must remember approved information, recall it appropriately, learn from verified
outcomes and make reasoned internal decisions. It must remain auditable,
tenant-isolated and subject to explicit human approval for consequential actions.
