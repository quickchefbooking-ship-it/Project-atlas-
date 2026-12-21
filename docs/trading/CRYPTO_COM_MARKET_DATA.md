# Crypto.com public spot market data for Professor research

**Status:** read-only market-data adapter implemented on a draft branch. No
credentials, account access, order endpoints, or trading permissions are used.

## Product boundary — important

The Crypto.com App Agent Key and Crypto.com Exchange API are separate products.
This adapter uses only the unauthenticated **Crypto.com Exchange public market
data** API at `https://api.crypto.com/exchange/v1`. It does not connect to the
user's Crypto.com App account and cannot read its balance or place orders.

Crypto.com Exchange documents:
- `GET /public/get-instruments` for instrument metadata, including instrument
  type and tradability.
- `GET /public/get-candlestick` for historical OHLCV data, with supported
  intervals from 1 minute to monthly and timestamped OHLCV rows.

Official references:
- https://exchange-developer.crypto.com/exchange/v1/docs/api/rest/public-get-candlestick
- https://exchange-developer.crypto.com/exchange/v1/docs/api/rest-single-page/

Live instrument metadata was checked on 21 December 2026. The Exchange catalog
returns spot currency pairs with `inst_type: CCY_PAIR` (not `SPOT`); for example,
`BTC_USD` and `BTC_USDT` are listed as tradable `CCY_PAIR` instruments. This
metadata classification is specific to the Exchange API and does not confirm
that the same pair is available for the user's Crypto.com App account.

## Adapter controls

- No API key or secret is requested or stored.
- HTTPS only, bounded request timeout and response size.
- Instrument must be explicitly returned as `CCY_PAIR`, classified as `DIGITAL_CURRENCIES`, and marked tradable.
- Perpetual, futures, unknown and non-tradable instruments are rejected.
- Only a bounded timeframe allow-list and maximum 500 candles are accepted.
- Candle OHLCV values are validated for finite positive prices, valid high/low
  ranges and non-negative volume.
- Duplicate timestamps are rejected and output is sorted chronologically.
- In-progress candles are excluded using the caller's explicit as-of time.
- Adapter exposes no private endpoints, account methods, or order methods.

## Known limits / next checks

1. Confirm the intended spot pair(s) are present in the live Exchange instrument
   catalogue before choosing a symbol for research.
2. Verify the historical coverage and pagination behavior for each pair and
   timeframe. This first version caps a single response at 500 candles.
3. Compare the returned series with an independent source for a sample period.
4. Persist provenance: source, instrument, interval, requested time window,
   fetch time, and any missing candle gaps.
5. Connect the completed-candle feed to the paper-trading simulator.

The Crypto.com Exchange public feed is a market-data source for research; it
must not be represented as the Crypto.com App's own private account API.
