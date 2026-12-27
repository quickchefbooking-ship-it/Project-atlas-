# Professor Adaptive Trade Decision Engine — requirements v1

## Objective
Build a research-led decision system that identifies market regimes, evaluates entries, defines invalidation and exits before entry, and learns from recorded outcomes. The objective is positive net expectancy after costs over a sufficiently large out-of-sample sample. Profit is not guaranteed. This is a build specification, not an implemented or enabled execution engine.

## 1. Market understanding and regime detection
For each approved instrument, maintain timestamped, point-in-time features:
- Multi-timeframe trend direction and strength.
- Realised volatility and volatility regime.
- Momentum and reversal measures.
- Volume, spread, order-book depth and order-flow measures where reliable data exists.
- Liquidity, stale-data and abnormal-market quality flags.
- Cross-asset correlation and broad market context.

Classify regimes (trending, ranging, high-volatility, illiquid/dislocated, uncertain) using reproducible rules or validated probabilistic models. Permit a no-trade/uncertain state. Fix regime definitions before evaluating a test period to avoid hindsight.

## 2. Entry decision
A strategy may propose an entry only when its regime is eligible; its signal uses only data available at decision time; expected gross edge exceeds estimated fees, spread, slippage and other applicable costs by a predeclared margin; liquidity and data-quality checks pass; and the entry has defined invalidation, stop/exit logic, time horizon and position size. Portfolio exposure, concentration and drawdown constraints must pass. A confidence score is not a probability unless calibrated out of sample.

## 3. Exit decision
Every proposed trade must specify before entry:
- Protective stop / thesis invalidation.
- Profit-taking or trailing-exit rule.
- Time stop when the expected move fails to develop.
- Regime-change exit when the strategy premise is no longer valid.
- Emergency risk exit for data, venue or execution faults.

Do not move stops farther away merely to avoid realising a loss. Evaluate partial exits only with a complete execution and fee model.

## 4. Risk and portfolio gates
Risk controls are independent of alpha strategies and cannot be overridden:
- Per-trade risk budget and position-size cap.
- Aggregate open-risk and notional caps.
- Correlation and concentration limits.
- Daily/rolling loss and maximum drawdown circuit breakers.
- Stop-loss streak guard and cooldown.
- Maximum order rate and duplicate-order protection.
- Liquidity and spread limits.
- Kill switch and safe handling of API/network errors.

Thresholds must be auditable and owner-approved. Default mode is paper trading.

## 5. Learning from every trade
Record immutable event history for market snapshot and timestamps; strategy/version and regime; signal and expected edge/cost estimate; proposed and actual prices, fills, fees, slippage and latency; sizing and risk-gate decisions; exit reason and realised net P&L; adverse/favourable excursion; and data/execution anomalies. Compare the original thesis with outcomes. Separate strategy skill from market beta, luck and regime. Lessons remain hypotheses until validated; learning cannot grant new permissions.

## 6. Validation gates
1. Unit tests for indicators, regimes, sizing, costs and exits.
2. Leakage and timestamp-alignment tests.
3. Historical simulation with fees, spread, slippage, latency, partial fills and funding where relevant.
4. Chronological out-of-sample and walk-forward tests.
5. Multiple-testing and backtest-overfitting controls; log all experiments.
6. Stress tests for gaps, volatility spikes, liquidity collapse, stale data and API failures.
7. Paper trading over a predeclared sample (initial 500 trades, then 2,500+ where opportunities permit).
8. Report net expectancy, confidence intervals, profit factor, win/loss distribution, max drawdown, tail losses, turnover, exposure, fill quality and results by regime/instrument.
9. Promote only if predeclared criteria are met and independently reviewed.
10. Live trading remains disabled until separate explicit owner approval and operational/security review.

## 7. Trade-count principle
Hundreds or thousands are validation sample goals and potential operating capacity, not quotas. Never force trades to reach a target. If no qualifying edge exists, remain flat. High turnover is acceptable only when after-cost expectancy and execution quality remain demonstrably positive.

## 8. Dashboard
Show current regime and data freshness, eligible strategies, candidate entries and rejection reasons, planned exits/invalidation, estimated costs, portfolio risk, circuit-breaker status, paper/live mode, and performance by strategy, instrument and regime. Distinguish simulated, paper and live results.

## 9. Initial strategy families
- Trend-following / momentum.
- Mean reversion, only in validated range regimes.
- Breakout, with volatility and liquidity confirmation.
- Statistical relative-value/arbitrage, only with robust stationarity and executable-cost evidence.
- Regime-aware ensemble, only after component strategies are independently evaluated.

No family is presumed profitable. Each must beat simple baselines out of sample after costs.

## 10. Safeguards
No guaranteed-profit claims; no mandatory trade frequency; no leverage or derivatives by default; no credentials in chat/source control; no live orders, deposits, withdrawals or deployment from this specification. Research informs hypotheses, not overrides to test evidence or risk controls.
