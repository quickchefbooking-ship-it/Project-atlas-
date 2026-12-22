# Professor Trading Research Knowledge Stream — v1

**Purpose:** A curated, attributable research index for the Professor's quantitative trading department. This is a research seed, not a claim that full books have been ingested or that any strategy is profitable.

**Content policy:** Store bibliographic metadata, original links, short independently written summaries, mathematical concepts, assumptions, limitations and testable hypotheses. Do not store or reproduce full copyrighted books/articles unless the project has an appropriate licence or the user supplies authorised material.

**Status:** Curated seed records. Not yet connected to the live Professor retrieval pipeline. No strategies are approved for live trading.

## Research records

### R001 — Marcos López de Prado, *Advances in Financial Machine Learning* (2018)

- **Topics:** financial ML, labeling, sample weighting, feature importance, purged cross-validation, backtest overfitting.
- **Useful methods to investigate:** triple-barrier labeling; purged/embargoed cross-validation; combinatorial purged cross-validation; fractional differentiation; probability of backtest overfitting.
- **Implementation hypotheses:** use purged time-series validation; prevent future information leaking into features or labels; report the number of strategy trials and selection bias.
- **Limitations:** methods do not guarantee predictive edge; implementation details and market-specific assumptions require validation.
- **Source:** Wiley book catalogue / publisher edition. ISBN 978-1-119-48208-6.

### R002 — Ernest P. Chan, *Algorithmic Trading: Winning Strategies and Their Rationale* (2013)

- **Topics:** mean reversion, momentum, statistical arbitrage, strategy research and implementation.
- **Useful methods to investigate:** stationarity checks; spread construction; signal half-life; entry/exit thresholds; transaction-cost-aware returns.
- **Implementation hypotheses:** mean-reversion strategies should be disabled when their stationarity or regime assumptions fail; thresholds must be selected on training data and evaluated out of sample.
- **Limitations:** examples and parameters in a book are not current crypto signals; costs and market structure differ across venues.
- **Source:** Wiley, ISBN 978-1-118-46014-51 (verify edition/ISBN before automated citation).

### R003 — John J. Murphy, *Technical Analysis of the Financial Markets* (1999)

- **Topics:** trend, momentum, volume, support/resistance and chart-based technical analysis.
- **Useful methods to investigate:** moving-average trend filters; momentum confirmation; volume confirmation; multi-timeframe context.
- **Implementation hypotheses:** use technical indicators as features or filters, not as standalone proof of an edge; evaluate incremental predictive value against simple baselines.
- **Limitations:** chart patterns can be subjective; avoid hindsight selection and data-snooping.
- **Source:** New York Institute of Finance / Pearson edition. ISBN 978-0-7352-0066-1 (verify edition before automated citation).

### R004 — Nassim Nicholas Taleb, *Dynamic Hedging* (1997) and *Fooled by Randomness* (2001)

- **Topics:** nonlinear exposure, options, tail risk, uncertainty, randomness and survivorship bias.
- **Useful concepts:** convexity; gap risk; fat tails; model uncertainty; distinguish luck from skill.
- **Implementation hypotheses:** stress-test beyond normal-volatility assumptions; do not infer strategy quality from a short winning streak; report tail-loss scenarios.
- **Limitations:** conceptual risk lessons are not a ready-made crypto trading strategy.
- **Sources:** Wiley / publisher records for the respective editions.

### R005 — Larry Harris, *Trading and Exchanges: Market Microstructure for Practitioners* (2003)

- **Topics:** order books, liquidity, bid/ask spreads, market participants, execution and market impact.
- **Useful methods to investigate:** spread and depth measurements; liquidity filters; execution-cost modelling; marketable versus passive order trade-offs.
- **Implementation hypotheses:** reject signals when spread/depth makes expected net edge inadequate; model partial fills and adverse selection.
- **Limitations:** venue microstructure changes; Crypto.com-specific behaviour must be measured from its own market data.
- **Source:** Oxford University Press, ISBN 978-0-19-514470-3.

### R006 — Robert Carver, *Systematic Trading: A Unique New Method for Designing Trading and Investing Systems* (2015)

- **Topics:** position sizing, risk targeting, combining systems, diversification and portfolio construction.
- **Useful methods to investigate:** volatility scaling; forecast scaling; instrument diversification; portfolio risk budgets.
- **Implementation hypotheses:** size positions from volatility and risk budgets, not a fixed arbitrary wallet percentage; cap correlated exposures.
- **Limitations:** parameter choices must reflect the account, venue, liquidity and user's approved risk limits.
- **Source:** Harriman House, ISBN 978-0-85719-445- башка.

## Peer-reviewed and academic research records

### R007 — Bailey, Borwein, López de Prado and Zhu, “The Probability of Backtest Overfitting” (2017)

- **Topics:** multiple testing, selection bias and backtest overfitting.
- **Method to investigate:** combinatorially symmetric cross-validation and probability-of-backtest-overfitting estimation.
- **Implementation hypothesis:** strategy selection must account for the number of trials, not just the winning backtest.
- **Source:** *Journal of Computational Finance*; DOI 10.21314/JCF.2016.322.

### R008 — Harvey, Liu and Zhu, “...and the Cross-Section of Expected Returns” (2016)

- **Topics:** multiple hypothesis testing and the factor-discovery problem.
- **Method to investigate:** higher significance thresholds when many candidate signals have been tested.
- **Implementation hypothesis:** maintain an experiment registry and penalise repeated parameter/feature mining.
- **Source:** *The Review of Financial Studies*, 29(1), 5–68; DOI 10.1093/rfs/hhv059.

### R009 — Lo, Mamaysky and Wang, “Foundations of Technical Analysis: Computational Algorithms, Statistical Inference, and Empirical Implementation” (2000)

- **Topics:** computational pattern recognition and statistical evaluation of technical analysis.
- **Method to investigate:** formalise chart patterns as algorithms and test conditional return distributions.
- **Implementation hypothesis:** replace subjective pattern labels with reproducible definitions and statistical baselines.
- **Source:** *The Journal of Finance*, 55(4), 1705–1765; DOI 10.1111/0022-1082.00265.

### R010 — Fama and French, “Common Risk Factors in the Returns on Stocks and Bonds” (1993)

- **Topics:** factor models and risk attribution.
- **Method to investigate:** distinguish systematic exposures from apparent strategy alpha.
- **Implementation hypothesis:** report market beta and common-factor exposure where appropriate; do not call broad market exposure skill.
- **Source:** *Journal of Financial Economics*, 33(1), 3–56; DOI 10.1016/0304-405X(93)90023-5.

## Research-to-code protocol

For every candidate method:

1. Create a research record with bibliographic source, version/date, access rights and a short original summary.
2. State the hypothesis, mechanism, assumptions and expected failure modes.
3. Define features using only information available at decision time.
4. Define a baseline and a preregistered evaluation protocol before parameter tuning.
5. Use chronological train/validation/test splits, walk-forward evaluation and purging/embargo where labels overlap.
6. Include fees, spread, slippage, latency, partial fills and funding costs where relevant.
7. Report net returns, volatility, Sharpe/Sortino with caveats, maximum drawdown, turnover, exposure, tail loss and trade count.
8. Track all experiments to control multiple testing and selection bias.
9. Promote only to paper trading after review; paper results are not proof of future profitability.
10. Live execution requires separate security, risk and owner approval.

## Knowledge-stream schema

Each record should ultimately be stored as structured metadata:

- `record_id`
- `title`, `authors`, `year`, `publisher_or_journal`, `doi_or_isbn`, `source_url`
- `access_rights` and `ingestion_status`
- `topics`, `methods`, `assumptions`, `limitations`
- `testable_hypotheses`, `related_strategy_ids`
- `department_scope`, `trust_level`, `review_status`
- `created_at`, `reviewed_at`, `source_version`

## Governance

- This seed is educational research, not investment advice or a trade recommendation.
- No source's reputation is treated as proof of profitability.
- The Professor must cite the research record used for each strategy proposal.
- Unverified claims and uncertain bibliographic details must be marked for verification.
- Research records cannot grant API permissions or enable live execution.
- Do not ingest pirated scans or bypass access controls.
