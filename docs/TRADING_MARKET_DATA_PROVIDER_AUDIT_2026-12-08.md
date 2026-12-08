# TRADING — Free Market-Data Provider and Rights Audit

**Date:** 2026-12-08  
**Scope:** Multi-asset adaptive trading research and paper trading for a commercial-capable AtlasOnePro product.  
**Constraint:** £0 recurring spend, no paid services/credits, no API secrets or broker access, read-only only.

## Decision summary

No provider has yet been verified as a suitable **free, commercially licensed, automated OHLCV source across crypto, equities/ETFs, indices and commodities**. Public endpoints and free API tiers do not by themselves grant commercial, algorithmic-use, caching or redistribution rights.

Do not connect a provider to the trading engine or treat downloaded data as eligible for strategy decisions until its current terms explicitly permit the intended use.

## Provider assessment

| Source | Free/public access | Rights and restrictions found | Fit for TRADING |
|---|---|---|---|
| Kraken public OHLC REST | Public OHLC endpoint is documented; API endpoint is accessible without private account credentials | Kraken Global Terms include restrictions on automated scripts/bots, third-party applications and commercial exploitation of platform content without consent. API availability is not treated as a commercial-use licence. | **NOT APPROVED** pending written permission covering automated commercial market-data use |
| Coinbase Exchange public candles | Public candle endpoint is documented | Coinbase Market Data License restricts use to personal/research contexts, third-party applications/end-user products, redistribution and AI/ML or algorithmic use. | **NOT APPROVED** |
| CoinGecko Demo API | $0 Demo plan with attribution and usage limits | Terms make the applicable licence plan-dependent. The free Demo tier does not establish a clear commercial licence for this product; commercial licensing is associated with paid tiers. | **NOT APPROVED** under the no-paid constraint |
| CoinPaprika free API | Free access is available | Free access is personal-use only; commercial usage is tied to paid plans. | **NOT APPROVED** |
| IEX Historical Data / HF Data Library | Public historical dataset exists; dataset-card material is CC BY 4.0 | The underlying IEX Historical Data Terms describe the data as a reference point and not as a basis for trading decisions. Dataset-card licensing does not override the underlying raw-data terms. | **NOT APPROVED** as a strategy/backtest decision source |
| Stooq | Public downloadable price files are discoverable | No sufficiently clear authoritative commercial/automated-use licence was verified in this audit. | **NOT APPROVED** pending rights confirmation |
| Alpha Vantage free tier | Free tier exists; API key required; request limits apply | A free quota is not evidence of a commercial/algorithmic-use grant. Commercial rights and data storage/redistribution scope were not verified. | **NOT APPROVED** pending explicit rights confirmation |
| Frankfurter / ECB reference rates | Free, no API key; daily reference-rate API; Frankfurter documentation states commercial use is permitted | Daily reference rates, not exchange-traded OHLCV or intraday execution prices. Use as FX conversion/macro context only; preserve source and timestamp attribution. | **CONDITIONALLY SUITABLE** for daily FX reference context, not trading fills/signals |
| World Bank Commodity Markets (“Pink Sheet”) | Public monthly commodity price series | World Bank data is published under CC BY 4.0 terms, with attribution. Monthly observations are macro context, not OHLCV. | **CONDITIONALLY SUITABLE** for slow commodity/macro context, not execution signals |

## Technical consequences

1. Keep the current synthetic OHLCV fixtures explicitly labelled "synthetic"; they are for tests and deterministic backtests only.
2. The adaptive strategy, backtest, risk gate, paper ledger and orchestration currently consume caller-supplied validated bars. No live provider is wired.
3. Do not relabel daily reference rates or monthly commodity observations as OHLCV by copying a single price into open/high/low/close. Preserve them as a separate reference-observation type.
4. Provider adapters must retain source ID/version, observed timestamp, data status, instrument identity, interval, completeness and any licence/attribution metadata.
5. Provider eligibility must be fail-closed. "synthetic", "indicative", stale or incomplete data cannot approve paper orders.
6. A provider must explicitly permit commercial automated use, historical storage/caching, derived indicators/algorithmic decisions, user-facing display and any redistribution required by the product. Confirm rate limits and exchange-specific attribution requirements.
7. A public endpoint, no-auth request, free quota or open-source client library does not independently grant rights to the underlying data.

## Unblock action

TR7 remains **BLOCKED for live OHLCV integration**. Unblock only when one of these conditions is met:

- A free provider's current licence explicitly covers the intended commercial automated use and all required data handling; or
- Written permission from the data owner covers the intended use.

No paid tier, key, provider connection or external account was activated during this audit.

## Sources reviewed

- Kraken REST API OHLC documentation: https://docs.kraken.com/api/docs/rest-api/get-ohlc-data
- Kraken Global Terms: https://www.kraken.com/legal/global-terms
- Coinbase Exchange public candles: https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles
- Coinbase Market Data License: https://www.coinbase.com/legal/market_data_license
- CoinGecko API Terms: https://www.coingecko.com/en/api_terms
- CoinGecko API pricing/licence tiers: https://www.coingecko.com/en/api/pricing
- CoinPaprika API terms and plans: https://coinpaprika.com/api/
- IEX Historical Data Terms: https://www.iex.io/legal/hist-data-terms
- Alpha Vantage API documentation and plans: https://www.alphavantage.co/documentation/
- Frankfurter documentation: https://frankfurter.dev/
- ECB Data Portal API overview: https://data.ecb.europa.eu/help/api/overview
- World Bank Commodity Markets: https://www.worldbank.org/en/research/commodity-markets

**Audit result:** no live trading data provider approved; Frankfurter and World Bank data are limited to low-frequency reference/macro context under their respective terms.