# Connector contract — market data and health adapters

## Scope

This contract describes modular integration seams for Forex, Indian markets (NSE, BSE and indices), Crypto, and broker/trading platforms. It standardizes capability discovery, health and read-only market snapshots. It does not implement a vendor connection, request credentials, or submit orders.

## Safety defaults

- A newly constructed adapter is `NOT_CONFIGURED` or `OFFLINE` until it proves otherwise.
- Default result is `WAIT / NO-ACTION`.
- No live data means no candles, quotes, spread, pattern output or momentum output.
- Do not substitute demo, random, cached-unknown-age or placeholder values as market data.
- A connection health response is not proof that a snapshot is current. Snapshot freshness must be checked separately.
- This interface contains no order placement or cancellation method. Never add one to the data adapter as a convenience.
- Any future execution adapter is a separate, explicitly reviewed component. It must require explicit per-action manual confirmation and a passing risk guard. No voice, pattern or connector event may auto-confirm.

## Market categories

`FOREX`, `INDIAN_EQUITY`, `INDIAN_INDEX`, `CRYPTO`, `BROKER_PLATFORM`, and future provider-specific categories. Market category is not a substitute for venue, instrument ID, quote currency, exchange calendar, tick size or timezone metadata.

Adapters advertise `provider_id`, supported categories, supported capabilities, and whether a capability is read-only. Examples of possible read-only capabilities: health, instrument lookup, candle history, quote snapshot and session calendar. Unsupported capability must be explicit; do not silently route it to a different provider.

## Health state vocabulary

- `NOT_CONFIGURED`: no user setup/provider credentials; no network operation.
- `OFFLINE`: disabled or disconnected; no live snapshot.
- `CONNECTING`: a connection attempt is in progress; no live snapshot is implied.
- `HEALTHY`: provider health check succeeds; data freshness still must be validated.
- `DEGRADED`: partial service, throttling or non-fatal provider problem.
- `STALE`: last snapshot exceeds the configured age limit.
- `ERROR`: provider/API failure; include a safe, non-secret error code/reason.

Do not display `HEALTHY` as `LIVE` without a fresh data timestamp. Never include API key values, auth headers, account identifiers or raw secrets in health output/logs.

## Snapshot contract

A snapshot should include:

- market category and venue/provider;
- canonical instrument ID and user-facing symbol;
- timeframe and data interval;
- source timestamp in timezone-aware UTC;
- received timestamp in timezone-aware UTC;
- freshness state (`LIVE`, `STALE`, `OFFLINE`, `ERROR`, `UNAVAILABLE`);
- bar/quote values only when actually returned by a provider;
- provenance metadata sufficient to audit provider/source and normalization version.

Each OHLCV bar must be time-ordered and validated: finite values, `low <= min(open, close) <= max(open, close) <= high`, non-negative volume when volume is present, and timezone-aware timestamp. Reject malformed data. Do not sort silently when ordering errors would hide a provider defect.

Offline snapshots have an empty bars collection and no quote. They carry `OFFLINE`/`UNAVAILABLE` status and a reason. A no-data result is not an exception if the provider is unconfigured; transport/authentication failures should have typed error status without exposing secrets.

## Adapter lifecycle

1. Construct without side effects; no credentials or network calls at import time.
2. Read declared provider capabilities and current health.
3. Request a user-selected market/symbol/timeframe only through a verified adapter method.
4. Validate provenance, timestamp, freshness and OHLCV invariants before UI, TECH or risk use.
5. Cancel/dispose resources using a documented lifecycle hook when the app closes.
6. Surface bounded retry/backoff status without freezing Kivy's UI thread. Network IO belongs off the UI thread and returns typed results to the Kivy main loop.

## Extensibility requirements

- Provider modules should implement the shared abstract interface and remain isolated from UI widgets.
- Normalize symbol and venue through explicit provider metadata. Do not assume `NSE:`/`BSE:`/crypto symbol syntax is globally canonical.
- Respect venue session calendars, holiday schedules, quote currencies and instrument precision.
- Make rate limits, entitlements, delayed-feed status and source timestamps visible in health/capability metadata.
- Connector registry should support injection in tests. Production defaults must register only offline/unconfigured adapters until configured by a user through an approved settings flow.
- Credentials belong in an approved secure secret store, not source files, `.env` committed to git, handoff documents or logs.

## UI-facing typed results

The UI should consume a typed health report and snapshot result. It must be able to distinguish no provider configured, provider disconnected, stale feed, delayed feed, invalid data and fresh data. It must never infer missing state from a `None` value alone.

In all non-fresh states: show status, clear or mark the chart as unavailable, disable derived pattern/momentum layers, and show `WAIT / NO-ACTION`. Do not keep old candles on screen under a new symbol/timeframe label.

## Manual confirmation boundary

A manual confirmation is explicit, visible and tied to a single concrete user-requested action. It is not implied by tapping a chart, selecting a symbol, asking a voice assistant, receiving a pattern notification, enabling a connector, or passing a risk calculation. This package has no execution method, so confirmation never causes an order here.

## Contract tests

- Offline/unconfigured adapter construction performs no network or order action.
- Offline result contains no bars or quote; UI shows `OFFLINE / NO LIVE DATA`.
- Health `HEALTHY` with stale snapshot still returns stale data state.
- Invalid OHLCV, non-finite numbers, naive timestamps and out-of-order bars are rejected.
- Provider capability is not available unless declared.
- Error/log output never exposes secret values.
- No method or test path submits a broker order.
- All market categories remain extensible without UI/risk coupling to a vendor SDK.