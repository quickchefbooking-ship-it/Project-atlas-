# Crypto research expansion — execution, liquidity, integrity and tail risk

Curated research records for the Professor's crypto research stream. These are bibliographic summaries and hypotheses, not full-text ingestion, trading signals or proof of profitability. Verify access rights before obtaining full texts.

## C009 — Angerer, Gramlich and Hanke (2025), “Order Book Liquidity on Crypto Exchanges”

- Journal: Journal of Risk and Financial Management, 18(3), 124.
- DOI: 10.3390/jrfm18030124.
- Research: intraday liquidity across cryptocurrencies and exchanges; order-book variation and liquidity-dependent trading costs.
- Engineering hypothesis: estimate spread, depth and order-book variation before each proposed trade; size or defer execution when liquidity costs erase expected edge.
- Limitation: results are sample- and venue-dependent; reproduce on Crypto.com instruments and current fee tiers.
- Publisher: https://www.mdpi.com/1911-8074/18/3/124

## C010 — Silantyev (2019), “Order flow analysis of cryptocurrency markets”

- Journal: Digital Finance, 1, 191–218.
- DOI: 10.1007/s42521-019-00007-w.
- Research: trade-flow imbalance and order-flow imbalance as explanatory variables for short-horizon price changes in a crypto perpetual market.
- Engineering hypothesis: evaluate signed trade-flow imbalance and quote/order-book imbalance as features, with timestamp alignment and strict next-event prediction.
- Limitation: one venue/instrument and historical sample; contemporaneous explanatory power is not necessarily predictive alpha.
- Publisher record: https://link.springer.com/article/10.1007/s42521-019-00007-w

## C011 — Jeon, Samarbakhsh and Hewitt (2021), “Fragmentation in the Bitcoin market: Evidence from multiple coexisting order books”

- Journal: Finance Research Letters, 39, article 101654.
- DOI: 10.1016/j.frl.2020.101654.
- Research: consolidated order books across exchanges; market fragmentation and costs of market orders.
- Engineering hypothesis: benchmark venue-specific liquidity and effective execution cost; do not assume a single venue's best price is the best executable price.
- Limitation: historical cross-venue snapshots; this project initially trades on Crypto.com, so no cross-venue routing is implied.
- Publisher: https://www.sciencedirect.com/science/article/pii/S1544612320301136

## C012 — Han (2024), “Price clustering on cryptocurrency order books at a US-based exchange”

- Journal: Journal of Behavioral and Experimental Finance, 41, article 100893.
- DOI: 10.1016/j.jbef.2024.100893.
- Research: round-number price clustering and order-book depth/price-impact relationships.
- Engineering hypothesis: test whether round-number clustering and depth distribution add predictive or execution information beyond simple price/volume baselines.
- Limitation: five USD-denominated assets and a specific exchange/time sample; no generalisation without replication.
- Publisher: https://www.sciencedirect.com/science/article/pii/S221463502400008X

## C013 — Cong, Li, Tang and Yang (2023), “Crypto Wash Trading”

- Journal: Management Science, 69(11), 6427–6454.
- DOI: 10.1287/mnsc.2022.XXXX (verify final DOI before automated citation).
- NBER Working Paper: 30783; DOI 10.3386/w30783.
- Research: statistical detection of suspicious/fabricated exchange volume patterns.
- Engineering hypothesis: treat reported volume as potentially contaminated; compare trade-size distributions, first-digit patterns and volume anomalies where sufficient raw data exists.
- Limitation: forensic signals can produce false positives; do not label an exchange or participant as manipulative based on one heuristic.
- NBER: https://www.nber.org/papers/w30783

## C014 — Le Pennec, Fiedler and Ante (2021), “Wash trading at cryptocurrency exchanges”

- Journal: Finance Research Letters, 43, article 101982.
- DOI: 10.1016/j.frl.2021.101982.
- Research: exchange-volume integrity using web traffic and wallet/fund metrics.
- Engineering hypothesis: volume-based strategy features require source-quality and exchange-integrity checks; use independent data corroboration where feasible.
- Limitation: historical exchange sample; findings do not establish current conduct by any specific venue.
- Publisher: https://www.sciencedirect.com/science/article/pii/S1544612321000635

## C015 — Ahelegbey, Giudici and Mojtahedi (2021), “Tail risk measurement in crypto-asset markets”

- Journal: International Review of Financial Analysis, article 101604.
- DOI: 10.1016/j.irfa.2020.101604.
- Research: extreme downside hedge/correlation measures and network relationships among crypto assets in stress.
- Engineering hypothesis: monitor conditional tail dependence and stress contagion; do not treat BTC, ETH and altcoins as independent simply because they are separate tickers.
- Limitation: model estimates depend on sample and specification; not a guaranteed hedge.
- Publisher: https://www.sciencedirect.com/science/article/pii/S1057521920302477

## C016 — Borri (2019), “Conditional tail-risk in cryptocurrency markets”

- Journal: Journal of Empirical Finance, 50, 1–19.
- DOI: 10.1016/j.jempfin.2018.11.002.
- Research: CoVaR and conditional tail exposure across major cryptocurrencies.
- Engineering hypothesis: include conditional tail-risk and correlated downside scenarios in portfolio-level risk checks.
- Limitation: historical relationships can change; CoVaR is a risk diagnostic, not a standalone position-sizing rule.
- Publisher: https://www.sciencedirect.com/science/article/pii/S0927539818300781

## C017 — Ghysels and Nguyen (2019), “Price Discovery of a Speculative Asset: Evidence from a Bitcoin Exchange”

- Journal: Journal of Risk and Financial Management, 12(4), 164.
- DOI: 10.3390/jrfm12040164.
- Research: informativeness of limit-order-book tiers and liquidity migration under volatility.
- Engineering hypothesis: compare top-of-book and deeper-book signals; incorporate adverse-selection and volatility-sensitive liquidity filters.
- Limitation: historical BTC-e market structure; replicate on current Crypto.com order books.
- Publisher: https://www.mdpi.com/1911-8074/12/4/164

## C018 — Easley, O’Hara, Yang and Zhang (2026), “Microstructure and market dynamics in crypto markets”

- Journal: Journal of Financial Markets, article 101071.
- DOI: 10.1016/j.finmar.2026.101071.
- Research: market microstructure metrics, including Roll measures and VPIN, and price dynamics across major cryptocurrencies using machine learning.
- Engineering hypothesis: evaluate order-flow toxicity and market-microstructure features as regime/risk filters, not automatically as directional trade triggers.
- Limitation: reproduce definitions, data construction and stability tests; avoid leakage and publication-period overfitting.
- Publisher: https://www.sciencedirect.com/science/article/pii/S1386418126000261

## C019 — Sila, Kocenda, Kristoufek and Kukacka (2026), “Determinants of wash trading in major cryptoexchanges”

- Journal: International Review of Financial Analysis, volume 117, article 105283.
- Research: volume roundness and Benford-law-based measures for assessing wash-trading patterns.
- Engineering hypothesis: add a cautious volume-integrity diagnostic and data-quality flags to research pipelines.
- Limitation: statistical indicators are not conclusive evidence; apply only as quality warnings and validate on known-clean/noisy datasets.
- Publisher: https://www.sciencedirect.com/science/article/pii/S1057521926002103

## C020 — “Trading Periodicity and Algorithmic Divide in Cryptocurrency Markets” (2026)

- Journal: Journal of Futures Markets, 46(5), 904–930.
- DOI: 10.1002/fut.70089.
- First published: 18 February 2026.
- Research: subsecond periodicity in Bitcoin/Ethereum spot and perpetual markets, linked to algorithmic liquidity-taking, volatility and transaction costs.
- Engineering hypothesis: measure intraday execution-cost periodicity; avoid assuming uniform spread, volatility and fill quality across the clock.
- Limitation: venue- and market-specific patterns; the initial Professor system may not have the subsecond data/latency needed to exploit these effects.
- Publisher: https://onlinelibrary.wiley.com/doi/10.1002/fut.70089

## Additional implementation safeguards

- Separate research features from live execution code; research records must never directly trigger orders.
- Keep source quality, venue, timestamp and data lineage alongside every market observation.
- Add data-integrity flags for stale quotes, crossed books, missing intervals, abnormal volume and suspected wash-trading patterns.
- Backtests must model order-book depth, partial fills, fees, spread, slippage, latency and adverse selection.
- Use portfolio-level stress tests for correlated drawdowns and liquidity shocks.
- Validate all methods on the target Crypto.com App spot instruments before any claim of transferability.
- Keep all strategies in research/paper mode until independently reviewed and explicitly approved.
