# UI specification — Titan Matic terminal

## Screen hierarchy

1. **Market HUD** at the top: symbol/instrument, venue/category, timeframe, spread, session and connection state.
2. **Primary chart card**: candle area, axes, crosshair/OHLC tooltip, layer toggle, timeframe selector and zone-selection feedback.
3. **TECH and risk status**: compact pattern/momentum observations, data quality, source timestamp and risk guard state. Do not present pattern output as guaranteed prediction or a trade instruction.
4. **Voice control panel** at the bottom: Mic/Listen, Mute/Speak, Stop and Copy Last Output.
5. **Connector health view**: provider, market, status, last update, data age and explicit live/offline label.

On small screens, allow vertical scrolling and preserve the chart's minimum usable touch region. Do not put destructive or trade-execution controls next to chart gestures. In this handoff, execution actions are absent.

## Visual tokens

- App background: `#0b0e14`.
- Card/panel background: `#121722`.
- Borders: thin, low-contrast blue-grey; never rely on the border alone to convey selection.
- Primary text: near-white with readable contrast. Secondary text: muted grey with sufficient contrast at small sizes.
- Positive/negative candle colors: distinct green/red selected for contrast against both background tokens. Add labels/icons where color-only communication would be ambiguous.
- Active tab/selection: high-contrast fill or indicator plus selected-state semantics.
- Disabled state: visibly muted and non-interactive; include a reason label or accessible hint when a control is unavailable.
- Use bundled Noto Sans Devanagari for Hindi glyph coverage where packaged. Keep fallback fonts declared for Latin/number rendering.

## Touch and button states

Every button and toggle must expose four visual and behavioral states:

| State | Required treatment |
|---|---|
| normal | Default surface, readable label/icon, visible hit area. |
| active | Persistent selected state, high-contrast accent and accessible selected property. |
| pressed | Immediate touch feedback distinct from active; no duplicate activation on drag release. |
| disabled | No action callback, muted appearance and optional reason. |

Minimum target is **48dp × 48dp**, including the effective hit area rather than only the glyph. Adjacent targets should not overlap. Use Kivy `dp()`/`sp()` units and test on narrow ARM64 handset layouts and scaled-density configurations.

## Market HUD

- Symbol: selected instrument only; no default implication of live availability.
- Timeframe: explicit current selection; changes must clear or recompute crosshair and overlays safely.
- Spread: show provider value, unit, and timestamp only when present and fresh. Otherwise show `—`.
- Session: derive from a configured market calendar/provider. Unknown session is `UNKNOWN`; do not guess a trading session from device local time.
- Health: show `OFFLINE / NO LIVE DATA` when not connected. A healthy API connection does not establish that data is live or current.

## Chart interactions

### Candle rendering

- Draw wick and body from validated OHLC bars. Enforce `low <= min(open, close) <= max(open, close) <= high` at data ingestion.
- Display no candles when snapshot state is offline, stale, missing or invalid. Do not fill the chart with synthetic market candles.
- Non-selected candles use approximately `0.25` alpha/opacity. Keep the selected candle and crosshair at full visual priority. Selected state must remain distinguishable for both up/down candles.
- Provide a no-data placeholder that repeats status and source, rather than a blank plot that could be mistaken for a flat market.

### Crosshair and OHLC tooltip

- Touch or drag on the plot moves a crosshair to the nearest existing candle; it must never fabricate an interpolated candle.
- Tooltip presents timestamp plus O/H/L/C and volume only when supplied. Values use the instrument's configured precision; do not infer precision from floating-point string formatting.
- Clamp tooltip to chart bounds and keep it clear of the active finger. Hide it on plot exit/cancel and reset it when symbol/timeframe changes.
- Crosshair does not trigger trading or confirmation.

### Zones, layers and timeframe

- Tap on a detected support/resistance/liquidity zone highlights its bounds, type, timeframe, source candle range and quality metadata.
- Zone highlight is reversible by tapping blank plot area or selecting another zone. Use selected semantics and a non-color visual indicator.
- Layer toggle controls visibility only; it must not change underlying data or risk state.
- Timeframe switch requests only a verified provider snapshot. Until data arrives, show loading/stale/offline status and clear incompatible overlays. Never reuse candles from a different timeframe while labeling them as current.

## Voice controls

- **Mic/Listen:** call the existing, verified app voice-input entry point. Show listening/permission/error state. Do not create a guessed `command_daemon.py` call.
- **Mute/Speak:** retain existing mute state and verified output route. Show state persistently and expose accessible label.
- **Stop:** stop current voice playback/listening through existing handlers; be idempotent.
- **Copy Last Output:** copy the last actual app voice/text output. If none exists, disable the control and explain why. Never generate placeholder trading advice.
- Keep voice controls separate from broker operations. Spoken text must not silently count as per-action trade confirmation.

## Health/status UI

Each connector row should provide provider ID, market category, state, last successful update (if any), data age, supported capabilities and a short human-readable reason. Use the state vocabulary in `CONNECTOR_CONTRACT.md`. Do not show a green “connected” indicator for an unconfigured/offline adapter. In offline mode show an empty chart and `WAIT / NO-ACTION` prominently.

## TECH/pattern registry

All outputs are observational and must carry market/timeframe/timestamp/source and quality. If bars are insufficient or stale, show `INSUFFICIENT DATA` instead of an inferred pattern.

**Chart patterns:** breakout, fakeout, ascending triangle, descending triangle, symmetrical triangle, rising wedge, falling wedge, channel, double top, double bottom, head and shoulders, inverse head and shoulders, support/resistance, liquidity zones.

**Candlestick patterns:** doji, bullish engulfing, bearish engulfing, hammer, shooting star, pin bar, marubozu, inside bar, morning star, evening star.

**Momentum/risk context:** market momentum is a separate measurement from pattern detection. Risk status comes from `risk_rules.py`; it can veto readiness but must not be overridden by a pattern label or voice command.

## Acceptance test checklist

- [ ] Layout uses the exact background/panel base colors and thin borders.
- [ ] Active tabs have high contrast and a non-color selection cue.
- [ ] Every button has normal/active/pressed/disabled behavior and a ≥48dp hit target.
- [ ] HUD exposes symbol, timeframe, spread, session and actual health state.
- [ ] Crosshair follows touch/drag and tooltip maps to real OHLC data.
- [ ] Non-selected candle opacity is near 0.25; selected candle stays legible.
- [ ] Tapping a zone highlights it; layer and timeframe toggles are usable.
- [ ] Missing/stale/offline data renders no fabricated candles and says `OFFLINE / NO LIVE DATA`.
- [ ] All four voice actions use verified existing handlers.
- [ ] Listed chart/candlestick pattern names appear in TECH coverage/spec.
- [ ] Screen works at narrow width, enlarged font scale, and Android touch density.
- [ ] Existing agents, Discipline Guard, LEARN, TECH and voice behavior remain intact.