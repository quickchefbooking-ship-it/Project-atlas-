# Crypto-specific research addendum

This addendum extends the Professor's initial trading research seed with cryptocurrency-specific evidence. It contains bibliographic records and testable research hypotheses, not full-text copies or trading recommendations. It is not yet connected to the live retrieval pipeline.

## C001 — Zaremba et al. (2021), “Up or down? Short-term reversal, momentum, and liquidity effects in cryptocurrency markets”

- Journal: International Review of Financial Analysis, 78, article 101908.
- DOI: 10.1016/j.irfa.2021.101908.
- Finding to investigate: short-term reversal appears in many less-liquid cryptoassets, while the largest and most tradable assets can exhibit daily momentum.
- Engineering implication: do not apply one reversal/momentum rule indiscriminately across assets; condition hypotheses on liquidity and asset universe.
- Limitation: historical sample and cross-sectional findings do not establish a profitable executable strategy today.
- Publisher record: https://www.sciencedirect.com/science/article/pii/S1057521921002349

## C002 — Hudson and Urquhart (2021), “Technical trading and cryptocurrencies”

- Journal: Annals of Operations Research, 297, 191–220.
- DOI: 10.1007/s10479-019-03357-1.
- Research: broad evaluation of nearly 15,000 technical trading rules across cryptocurrency markets, with controls for data-snooping.
- Engineering implication: benchmark simple rule families, control multiple testing and separately assess out-of-sample persistence; their reported Bitcoin out-of-sample results warn against assuming all signals persist.
- Limitation: historical rule performance is not a current live signal; execution costs and market regimes matter.
- Publisher record: https://link.springer.com/article/10.1007/s10479-019-03357-1

## C003 — Fieberg, Liedtke and Zaremba (2024), “Cryptocurrency anomalies and economic constraints”

- Journal: International Review of Financial Analysis, 94, article 103290 (verify final article metadata before automated citation).
- DOI: 10.1016/j.irfa.2024.103290 (verify).
- Research question: whether documented crypto return anomalies can be converted into economically viable trading profits after constraints.
- Engineering implication: focus on economically tradable assets; explicitly model turnover, liquidity, costs and regime dependence; avoid micro-cap anomalies that cannot be executed realistically.
- Limitation: findings depend on the sample, venue, strategy direction and cost assumptions.
- Record: https://ideas.repec.org/a/eee/finana/v94y2024ics1057521924001509.html

## C004 — Wang and Chong (2021), “Factor pricing of cryptocurrencies”

- Journal: The North American Journal of Economics and Finance, 57, article 101348.
- DOI: 10.1016/j.najef.2020.101348.
- Topics: size, momentum, volatility, skewness, jumps, liquidity and attention factors.
- Engineering implication: build crypto-specific risk/feature diagnostics and test whether features add information beyond market exposure.
- Limitation: factor explanatory power is not equivalent to a deployable short-horizon trading edge.
- Publisher record: https://www.sciencedirect.com/science/article/pii/S1062940820302308

## C005 — Lan and Frömmel (2025), “Risk factors in cryptocurrency pricing”

- Journal: International Review of Financial Analysis, 105, article 104389.
- DOI: 10.1016/j.irfa.2025.104389.
- Topics: market, size, momentum, supply dynamics, network activity, computing power, technology, governance, liquidity, volatility and attention.
- Engineering implication: extend the research feature catalogue beyond price-only indicators, but require data availability, timestamp integrity and out-of-sample incremental-value tests.
- Limitation: cross-sectional pricing factors do not automatically translate into intraday alpha.
- Publisher record: https://www.sciencedirect.com/science/article/pii/S1057521925004764

## C006 — Pindza (2026), “Microstructure alpha: hierarchical learning and cross-asset transfer in cryptocurrency markets”

- Journal: Frontiers in Blockchain, 9 (11 June 2026).
- DOI: 10.3389/fbloc.2026.1811716.
- Research: minute-level cryptocurrency market microstructure, hierarchical modelling, stability selection, gradient boosting, SHAP, meta-learning and purged walk-forward validation.
- Engineering implication: candidate framework for evaluating whether microstructure features transfer across assets and remain stable after costs and leakage controls.
- Limitation: recent study; independently reproduce methods and results before relying on them.
- Publisher record: https://www.frontiersin.org/journals/blockchain/articles/10.3389/fbloc.2026.1811716/full

## C007 — Svogun and Bazán-Palomino (2022), “Technical analysis in cryptocurrency markets: Do transaction costs and bubbles matter?”

- Journal: Journal of International Financial Markets, Institutions and Money, article 101601.
- DOI: 10.1016/j.intfin.2022.101601.
- Research: moving-average and breakout rules across daily and one-minute cryptocurrency data, examining transaction costs and bubble periods.
- Engineering implication: evaluate signals in different market regimes and include venue-specific costs before claiming profitability.
- Limitation: bubble-period performance may not generalise to ordinary markets or future conditions.
- Publisher record: https://www.sciencedirect.com/science/article/pii/S1042443122000816

## C008 — “Trading Periodicity and Algorithmic Divide in Cryptocurrency Markets” (2026)

- Journal: Journal of Futures Markets, volume 46, issue 5, pages 904–930; first published 18 February 2026.
- DOI: 10.1002/fut.70089.
- Topics: periodic trading activity in Bitcoin and Ethereum spot/perpetual markets and its relationship with volatility, transaction costs and price discovery.
- Engineering implication: investigate time-of-day/periodicity effects and execution-cost variation; do not assume uniform intraday liquidity.
- Limitation: venue- and market-specific patterns require independent replication.
- Publisher record: https://onlinelibrary.wiley.com/doi/10.1002/fut.70089

## Required crypto-specific research controls

1. Separate spot and derivatives research; do not transfer assumptions between them.
2. Record exchange, instrument, quote currency, timestamp convention and fee tier.
3. Include maker/taker fees, spread, slippage, latency, partial fills, funding and borrow costs where applicable.
4. Use survivorship-aware asset universes and historical listings/delistings where possible.
5. Condition signals on liquidity and volatility regimes; document regime definitions before testing.
6. Avoid micro-cap backtests whose apparent returns cannot be executed at realistic size.
7. Reproduce published findings independently and report both positive and negative results.
8. Keep every strategy in research or paper status until separate owner approval; this document does not enable live trading.
