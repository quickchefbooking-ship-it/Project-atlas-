# AtlasOnePro programme status — 9 December 2026

## Operating model

Professor is the central reasoning and governance head. Specialist arms must not become disconnected agents with their own unchecked authority. Each arm receives work through the capability registry, uses tenant-scoped data, records evidence and decisions, and operates within explicit permissions.

The default state for every new arm is **planned / disabled**. A department is not considered operational merely because its registry entry, UI or connector exists.

## Verified status by arm

- A consolidated cross-arm review branch is open as draft PR #129: https://github.com/quickchefbooking-ship-it/Project-atlas-/pull/129. Exact head `2a70b678e666ac940c8af5ffc01c1b84c7888604`: core CI #48240742474 passed **1,240 tests, 5 warnings, 0 failures**; security audit #48240742484 passed both dependency and static-analysis jobs. It contains the Professor review store, declarative strategy specification and paper-only adapter, security baseline, and planned Customer Operations department. No merge or deployment has occurred.
### Professor / central platform

- The Professor reasoning pipeline, evidence-linked evaluation, tenant memory and lesson review foundations exist in the Atlas repository.
- The department registry currently marks Professor active. Other specialist departments remain planned. Draft PR #128 registers Customer Operations as a confidential, Professor-dependent department in `planned` state (1,197 tests passed); no CRM connector or outbound action is enabled.
- The Professor strategy workshop is draft PR #124; exact-head CI previously passed 1,195 tests.
- No hosted provider or public login configuration is proven active by these repository checks.

### Trading

- PR #125 implements tenant/owner-scoped immutable Professor strategy candidates and independent append-only review decisions. Exact-head CI run #48234286099: 1,210 passed, 1 warning.
- In consolidated PR #129, strategy research now retrieves only approved, unexpired memory for the same verified owner/tenant and passes it into the existing Professor reasoning workshop; raw caller-supplied memory is rejected and `memory:read` is required. The workshop limits evidence retrieval to one source for this task so memory and evidence fit the provider prompt budget; an end-to-end test confirms the memory reaches the Professor prompt.
- PR #126 adds the bounded `adaptive_regime_v1` declarative strategy specification and an adapter that converts only independently approved candidates into a paper-only, execution-disabled configuration. Exact-head CI run #48235170343: 1,228 passed, 1 warning.
- PR #123 contains a separate adaptive paper-trading engine with risk and ledger foundations. It is not yet connected to Professor's approved candidate/review flow.
- No live broker, order execution or real market feed is enabled. Commercial/automated-use market-data rights remain unresolved.
- The adapter-to-engine mapping, risk-policy boundary, market-data licensing gate and deterministic simulation test matrix are documented in `docs/PROFESSOR_PAPER_ENGINE_INTEGRATION.md` on PR #129.

**Next trading gate:** reconcile the draft branch stack, wire the approved Professor specification to the paper engine, and run deterministic synthetic-fixture simulations with fees, slippage, position limits and walk-forward evaluation. Do not claim a strategy has an edge without out-of-sample evidence.

### Quick Chef / Hospitality

- The canonical application source is in the existing Replit app, not the connected GitHub repository; the connected Quick Chef repository contains only a README.
- A read-only Replit audit found the `/chef-subscription` page returns 404 on all three public hosts because the latest successful published build predates the workspace deep-link fix. The fix is present in workspace source; resolving the production 404 requires an owner-authorized publish.
- Current code paths include server-side TEST/LIVE separation, signed mode-specific webhooks, an idempotent billing event ledger, paid membership projection, profile evidence review and server-side Chef Portal entitlement checks. Production webhook pairing/delivery and actual paid entitlement have not been independently verified.
- Read-only audit evidence reported 285 offline subscription/webhook tests, 41 UI tests, TypeScript checks and a direct deep-link regression test passing. These are not proof of production payment processing.
- Source-only Replit workspace changes separate the current catalogue projection from the three historical editorialNutrition records, preserve their exact values/labels, add regression tests, and document the existing Diabetes paid-content endpoint in OpenAPI. Orval generation now passes after a narrowly scoped execa@9.6.1 → cross-spawn@7.1.1 override; the repeat-generation consistency check passes. The generated diff is limited to naming the existing empty owner-recovery request schema; the Diabetes endpoint/client types were already present and needed no generated changes.
- Latest focused verification: Diabetes billing/API suite **91/91**; rendered password-reset interaction **2/2**; full TypeScript check passed; catalogue sync confirms 100 current records and all three historical nutrition blocks unchanged/excluded. The first full suite was 1,521/1,534; the latest full run stopped with a process-launch ESRCH error, and three reset-flow test fixtures still used passwords shorter than the required 15 characters. A test-only fixture correction is underway; do not weaken the application policy.
- The workspace deep-link fix is still unpublished; public `/chef-subscription` returns 404 because the published build is older than the source fix. No publish, live Stripe call, production data read/write, payment activation or migration has been performed.

**Next Hospitality gate:** complete the source-only update, verify the full test report, then seek explicit approval before any publish that would clear the production 404.

### Business operations

The registry and Octopus plan provide the department architecture:

- Finance
- Hospitality
- HR
- Legal
- Media
- Trading
- Velvet

Only Professor is active. The first AI employee roadmap identifies Sales & Customer Operations as an early workflow. Draft PR #128 now registers `customer-operations` as a confidential, Professor-dependent department in `planned` state (1,197 tests passed); no CRM connector or outbound action is enabled.

**Proposed operating sequence:**
1. Customer Operations / CRM: lead intake, support triage, customer history and follow-up drafts.
2. Finance: read-only invoices, expenses, budgets and cash-flow reporting before any write capability.
3. Hospitality: Quick Chef subscriptions, chef onboarding, bookings and entitlement checks.
4. HR and Legal: document workflows with restricted access and human approval.
5. Media and Marketing: content planning and analytics; publishing/sending remains approval-gated.
6. Trading: paper-only until independently validated.
7. Velvet: separate 18+ age-gated product, isolated tenant/data boundary and dedicated compliance review.

No finance, CRM or HR production connector should be activated until its source, permissions, retention and audit requirements are agreed.

### Cybersecurity

- Draft PR #127 upgrades vulnerable pinned dependencies, hardens untrusted XML parsing with defusedxml, keeps the development server loopback-only, and adds free dependency and static-analysis workflows.
- Exact-head core CI run #48237259096: 1,200 passed, 7 warnings.
- Exact-head security audit run #48239941246 on consolidated PR #129: dependency audit and high-confidence Bandit gate passed.
- Nine medium-confidence B608 SQL-construction warnings remain visible and were manually reviewed as fixed/allowlisted SQL fragments with bound values. Review notes are in `docs/SECURITY_SCAN_REVIEW_2026-12-09.md`.
- These controls do not establish SOC 2, ISO 27001, Cyber Essentials or UK GDPR compliance and do not replace independent penetration testing.

**Next security gate:** review tenant-boundary and session lifecycle tests, establish secret scanning and source/build provenance, verify backup/restore and incident response, and build evidence for a formal control framework.

### Other connected business tools

Shopify, Stripe, Metricool, vidIQ and other business integrations belong behind the same capability and permission model. A connected account is not blanket authorization: start with read-only access, log provenance, and require explicit approval for payments, publishing, bulk messaging, account changes or other external writes.

## Priorities for the next work window

| Priority | Work | Completion evidence |
|---|---|---|
| 1 | Finish the Quick Chef source-only Replit update | Agent completion report, exact changed files, relevant tests and TypeScript checks |
| 2 | Complete Professor strategy specification and paper adapter review | Exact-head CI, adapter tests, no live execution |
| 3 | Reconcile Professor strategy branches with the paper engine | Draft integration branch, synthetic-data contract tests, no merge |
| 4 | Keep security baseline green and review residual SQL warnings | Exact-head dependency audit, Bandit report, documented findings |
| 5 | Define Customer Operations and Finance capability contracts | Tenant-scoped interfaces, read-only defaults, permission matrix and acceptance tests |
| 6 | Decide whether to publish the existing Quick Chef deep-link fix | Explicit owner approval; verify non-production first where available |

## Non-negotiable controls

- £0/free tooling unless separately authorized.
- GitHub-first; Replit only for the Quick Chef source emergency already identified.
- No live trading, broker connection or real orders.
- No live payment activation, Stripe secret inspection or production billing changes.
- No production database migrations, data copies or destructive sync.
- No publish/deploy without explicit owner approval.
- No secrets in source, prompts, logs or reports.
- Every business arm must have tenant isolation, least-privilege scopes, audit provenance and human approval for high-impact actions.
- Draft PRs remain unmerged until their branch dependencies and exact-head CI are reviewed.

## Definition of done

A work item is complete only when its exact branch/head is identified, tests and security checks have passed, remaining warnings are explained, and its operational state is described accurately. A draft PR, a code path or a green unit test is not evidence that a production service is live.
