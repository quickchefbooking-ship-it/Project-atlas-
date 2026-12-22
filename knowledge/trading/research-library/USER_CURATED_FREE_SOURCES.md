# User-curated free and legal trading research sources

Added from the user's supplied list on 2026-12-22. This is a source index and study plan, not full-text ingestion. Use public documentation and openly accessible papers where available; borrow books or use lawful library access rather than copying copyrighted books into the repository.

## Priority 1 — Risk protections

### S001 — Freqtrade protections documentation (2024.8)
URL: https://www.freqtrade.io/en/2024.8/includes/protections/

Study:
- StoplossGuard: pause trading after a defined pattern of stop-loss exits.
- MaxDrawdown: stop or pause after a configured drawdown threshold.
- CooldownPeriod: enforce a rest period after trades.
- Understand scope, lookback periods, trade limits and configuration semantics.

Professor adaptation:
- Implement equivalent protections as independent risk gates, not as strategy signals.
- Add tests for threshold boundaries, rolling windows, restarts and concurrent strategies.
- Define owner-approved global limits; strategies cannot override protections.
- Treat Freqtrade's implementation as a reference, not proof that its default parameters are suitable for this account.

### S002 — Freqtrade Hyperopt documentation (2025.9)
URL: https://www.freqtrade.io/en/2025.9/hyperopt/

Study:
- Parameter optimisation and objective functions.
- Train/test separation, overfitting and parameter stability.
- Repeated trials and selection bias.

Professor adaptation:
- Record every experiment and parameter search.
- Use chronological out-of-sample and walk-forward evaluation.
- Penalise complexity and unstable parameter regions.
- Do not select a strategy solely by its best backtest score.

## Priority 2 — Mean-reversion and strategy research

### S003 — Ernest P. Chan overview
URL: https://whitmantrading.com/terms/ernest-chan/

Study:
- Chan's background and published quantitative trading work.
- Mean-reversion hypotheses, stationarity, spread behaviour and practical testing.

Professor adaptation:
- Treat this overview as secondary biographical material; verify technical claims against Chan's books and primary sources.
- Candidate tests: stationarity diagnostics, half-life estimation, entry/exit threshold stability and cost-adjusted returns.

### S004 — Zaremba et al. (2021), “Up or down? Short-term reversal, momentum, and liquidity effects in cryptocurrency markets”
URL: https://www.sciencedirect.com/science/article/pii/S1057521921002349

Study:
- Reported differences between short-term reversal and momentum effects across liquidity/size segments.
- User notes the paper studies a broad universe (approximately 3,600 coins); verify exact sample and period from the paper before citing.

Professor adaptation:
- Segment assets by liquidity and size before comparing momentum/reversal.
- Avoid extrapolating small-coin effects to BTC/ETH.
- Re-test on survivorship-aware data and include fees, spread and slippage.

### S005 — “Impact of size and volume on cryptocurrency momentum and reversal”
URL: https://quantitative.cz/wp-content/uploads/2023/09/impact_of_size_and_volume_on_cryptocurrency_momentum_and_reversal.pdf

Study:
- Working-paper evidence on how size and volume may condition crypto momentum/reversal.
- Verify authors, version, date, sample construction and replication details from the PDF.

Professor adaptation:
- Treat as working-paper evidence until peer-reviewed status is established.
- Replicate only with time-consistent asset universes and realistic costs.

### S006 — “Altcoin-Bitcoin arbitrage” paper
URL: https://ar5iv.labs.arxiv.org/html/1903.06033

Study:
- Statistical-arbitrage approach and accompanying source code, subject to checking the paper's repository and licence.

Professor adaptation:
- Review assumptions, data period, pair construction, stationarity, execution and fee model.
- Inspect source-code licence before reusing code.
- Rebuild independently and compare to simple baselines; do not assume the paper's arbitrage remains available.

## Priority 3 — Books: lawful borrowing/access, not repository copying

### S007 — Ernest P. Chan, *Quantitative Trading: How to Build Your Own Algorithmic Trading Business*
Everand catalogue: https://www.everand.com/book/641209565/Quantitative-Trading-How-to-Build-Your-Own-Algorithmic-Trading-Business

Use:
- Borrow through a public library where available, or access through a lawful subscription/trial.
- Create short original notes with page references and citations.
- Focus on hypothesis formation, backtesting, execution and operational discipline.

### S008 — Ernest P. Chan, *Machine Trading: Deploying Computer Algorithms to Conquer the Markets*
Everand catalogue: https://www.everand.com/book/335379336/Machine-Trading-Deploying-Computer-Algorithms-to-Conquer-the-Markets

Use:
- Lawful library or subscription access.
- Create concise original summaries and record the edition/page references.
- Evaluate machine-learning workflow and deployment risks against current project architecture.

### S009 — Algorithmic trading books comparison
URL: https://patternswizard.com/best-algorithmic-trading-books/

Use:
- Secondary discovery list only.
- Verify every recommended title and author independently.
- Prioritise primary research, publisher records and lawful library availability.

## Study and implementation order

1. Read S001 and convert the three protections into explicit Professor risk-gate requirements.
2. Read S002 and implement experiment tracking, out-of-sample discipline and parameter-stability reporting.
3. Review S003 and Chan's books for mean-reversion research principles.
4. Reproduce S004 and S005's liquidity-conditioned momentum/reversal hypotheses.
5. Review S006 as an advanced research candidate only after basic validation infrastructure is in place.
6. Convert every accepted idea into a hypothesis, baseline, test plan, costs model and documented failure criteria.

## Governance and access

- This file records links and original study notes only; it does not contain the full books or papers.
- Do not bypass paywalls, scrape restricted content or commit unauthorised scans.
- Check source licences before copying code, datasets or substantial text.
- Secondary sources are not substitutes for the original paper/book.
- No strategy is approved for live trading by being added to this list.
- All strategy changes require reproducible tests and separate risk review.
