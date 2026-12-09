# Professor → paper trading engine integration contract

## Objective

The trading arm consumes a strategy specification researched by the central Professor, not a separately hardcoded strategy. Professor owns the research loop; the trading arm is a bounded paper-experiment executor.

This document describes the next integration step between the Professor strategy/review services and the separate adaptive paper engine in draft PR #123. It is a design contract, not evidence that runtime wiring is already live.

## Current components

1. **Professor reasoning workshop** — turns a validated research request into a strict declarative strategy candidate through the existing cognitive reasoning pipeline.
2. **Tenant memory** — supplies only approved, unexpired, non-superseded memories for the same verified tenant and owner. The strategy research service requires `memory:read` and rejects cross-owner or cross-tenant memory repositories.
3. **Strategy review repository** — stores immutable candidate snapshots and an append-only independent reviewer decision with digest/provenance.
4. **Paper adapter** — loads only an independently approved candidate and produces a typed `ApprovedPaperStrategyContract` with `paper_only=true` and `execution_enabled=false`.
5. **Paper engine** — runs deterministic simulations and records paper results; it has no broker or live-order authority.

## Adapter-to-engine mapping

| Professor contract | Paper engine configuration |
|---|---|
| `strategy_family=adaptive_regime_v1` | Allowlisted adaptive regime strategy implementation |
| `fast_window` | Fast moving-average window |
| `slow_window` | Slow moving-average window |
| `momentum_window` | Momentum lookback |
| `trend_threshold_bps` | Decimal trend threshold, basis points divided by 10,000 |
| `momentum_threshold_bps` | Decimal momentum threshold, basis points divided by 10,000 |
| `high_volatility_threshold_bps` | Decimal high-volatility threshold, basis points divided by 10,000 |
| `market_scope` | Explicit allowlisted asset-class mapping |
| `timeframes` | Explicit allowlisted completed-bar intervals |
| candidate ID + SHA-256 | Immutable strategy provenance on every paper run |
| reviewer identity + decision timestamp | Independent approval provenance on every paper run |

The adapter must not interpret free-form entry/exit/risk text as executable instructions. Those fields remain hypotheses and review context.

## Risk policy boundary

The current strategy specification contains indicator parameters only. It does not turn natural-language risk-control prose into numeric limits.

Before any paper engine integration, a separately versioned risk profile must define and validate:
- maximum position size and gross exposure;
- maximum daily loss and drawdown;
- maximum concurrent positions and trades per day;
- leverage policy (default none);
- fee, spread and slippage assumptions;
- handling for missing, stale, duplicated or out-of-order bars;
- kill-switch and run-abort conditions.

A candidate cannot weaken the engine's mandatory risk profile. Risk settings are supplied by platform policy, not by the candidate's free-form text.

## Market-data licensing and provenance gate

No real market-data provider is currently approved for commercial automated algorithmic use across the intended asset classes. Do not use an endpoint merely because it is public or free.

Before real data is accepted, the source registry must record and verify:
- provider and product identifier;
- licence/terms version and evidence URL;
- explicit commercial and automated/algorithmic use permission;
- caching, retention, derived-signal and redistribution/display permissions;
- supported asset classes, venues, instruments and intervals;
- retrieval time, dataset hash, source timestamp and quality status.

Until that gate is met, only deterministic synthetic fixtures may be used for integration and correctness tests. Synthetic fixtures must be clearly labelled and must never be presented as market evidence or a profitability result.

## Simulation correctness requirements

- Signals are calculated from completed bars only; entries occur no earlier than the next completed-bar open specified by the strategy contract.
- All evaluation is chronological. Do not randomly shuffle time-series observations.
- Separate research, validation and out-of-sample windows; never use the final test window to tune parameters.
- Apply fees, spread and slippage before evaluating results.
- Prevent look-ahead, survivorship, duplicate-bar and data-leakage errors.
- Record dataset hash, strategy hash, risk-profile version, engine version, time window and evaluation code version with every run.
- Report drawdown, volatility, turnover, exposure, trade count and benchmark comparison, not only headline return.
- A green simulation test is a correctness result, not proof of a profitable strategy.

## Adaptive learning loop

1. Professor retrieves approved tenant memory and relevant evidence.
2. Professor proposes a new versioned candidate through the cognitive reasoning pipeline.
3. The candidate is validated and stored as pending review.
4. A different authorized reviewer approves or rejects it with a reason.
5. Only an approved, owner-scoped candidate can be converted to a paper contract.
6. The paper engine runs deterministic experiments against licensed data or synthetic fixtures.
7. Results and provenance are returned as evidence to Professor; they do not automatically approve the next candidate.
8. Professor critiques failures and proposes a revised candidate; every revision receives a new immutable version and independent review.

There is no automatic promotion to live execution and no self-approval.

## Integration test matrix

- approved candidate maps every parameter to the correct engine field;
- pending, rejected, modified-digest, cross-tenant and cross-owner candidates are rejected;
- unsupported asset classes, timeframes, strategy families and parameter bounds are rejected;
- paper configuration is execution-disabled and exposes no order-placement operation;
- all supported asset-class mappings are deterministic;
- synthetic fixtures prove no look-ahead and next-bar timing;
- costs and risk profile are applied before metrics are calculated;
- repeated runs with the same strategy/data/risk/engine versions are reproducible;
- paper ledger records immutable provenance and cannot be silently rewritten;
- results are returned to Professor as evidence without auto-approval.

## Release gates

1. Review and reconcile draft PR #123 with consolidated PR #129; do not duplicate or merge branch content blindly.
2. Implement the typed adapter-to-engine mapping and integration tests in a combined review branch.
3. Complete risk-profile validation and synthetic fixture tests.
4. Verify a commercially permitted data source before any real market data is used.
5. Obtain explicit owner approval before any broker connection or live execution work; live execution is outside the current scope.

**Current state:** Professor research, approved-memory retrieval, independent candidate review and the paper-only contract exist in draft PR #129. The actual paper-engine runtime connection remains a future integration task.
