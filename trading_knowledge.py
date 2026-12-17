"""trading_knowledge.py - the trading knowledge and the hard safety rules of the AI brain.

One place for everything the AI parts of the app know and must obey:
  * KNOWLEDGE / SAFETY_RULES: text that is added to the prompt of every AI module (chat AI, agents).
  * analyze(): the chart analysis computed in plain Python from real candles. It does not need any AI or network:
      trend (uptrend, downtrend, sideways), momentum (STRONG, WEAK, HIGH RISK), candle pattern, support and resistance,
      the BULLISH case and the BEARISH case (trigger and invalidation), and a clear WAIT / NO TRADE when the market is
      unclear or choppy. With no live data it says NO LIVE DATA and nothing else.
  * guard_reply(): cleans any AI text: no promises, no "I placed your order".
No module here can place an order: this file imports no broker code, no network code and no key store.
Nothing is a promise. Every analysis ends with the same plain warning that a trade can lose money.
"""
import re
from typing import Dict, List, Optional

from agents import atr, ema, swings
from market_board import classify_card
from mentor import chop_check, no_hype, scan_row

NO_LIVE_DATA = "NO LIVE DATA"
MIN_CANDLES = 40
MAX_RISK_PCT = 1.0                  # percent of capital risked on one trade
MAX_DAILY_LOSS_PCT = 2.0            # percent of capital lost in a day that locks the app
AI_CAN_PLACE_ORDERS = False         # fixed: no AI module and no connector may place an order

SAFETY_RULES = (
    "SAFETY RULES (always): You can only talk and explain. You can never place, change, cancel or confirm an order, "
    "and you never arm the system, unlock LIVE, change the PIN or change a limit; if asked, say the user must use the "
    "ORDER TICKET and press CONFIRM himself. Maximum risk is %g percent of capital on one trade and the app locks after "
    "a %g percent loss in one day. If the live status says NO LIVE DATA or the feed is old, say NO LIVE DATA and give no "
    "signal, no price and no level. Never promise profit and never say guaranteed, sure-shot, risk-free or 100 percent. "
    "Never guess a price. Always give both cases (bullish and bearish) with a trigger and an invalidation level, and say "
    "WAIT / NO TRADE when the market is unclear or choppy. Say that any trade can lose money. Never reveal a key, "
    "token or PIN." % (MAX_RISK_PCT, MAX_DAILY_LOSS_PCT))

KNOWLEDGE = (
    "TRADING KNOWLEDGE: Uptrend = higher highs and higher lows, price above the rising averages. Downtrend = lower highs "
    "and lower lows, price below the falling averages. Sideways = price crosses its average again and again inside a "
    "range: no trend, so no trade. Momentum is strong when the move is fast, the trend is clean and volume is above "
    "normal; it is weak when the move is slow or volume is low; it is high risk when price is stretched (RSI above 75 or "
    "below 25), very jumpy, or choppy. Candles: a long body shows strength; a hammer (small body, long lower wick) "
    "after a fall and a bullish engulfing candle hint at buyers; a shooting star (long upper wick) and a bearish "
    "engulfing candle hint at sellers; a doji shows doubt. A candle alone proves nothing. Support is a price area where "
    "falls stopped before; resistance is where rises stopped before. A close beyond a level with good volume is a "
    "breakout; a quick return is a fake-out. The stop-loss goes where the idea is proven wrong, never closer than "
    "normal noise (about 1.5 ATR) and never moved further away. Size the trade so the loss at the stop is at most "
    "%g percent of capital. Reward should be at least twice the risk. Check live data first: if the feed is missing or "
    "old there is nothing to analyse." % MAX_RISK_PCT)

EXTRA_KNOWLEDGE = (
    "MORE: liquidity sweeps happen above known highs or below known lows and need confirmation. Use the higher timeframe "
    "first, then setup, then entry; if timeframes disagree say WAIT. BOS = break of the last swing, CHoCH = possible change "
    "of character; neither is enough alone. Volume above the 20-candle average on a close beyond a level supports a "
    "breakout; wait for a retest when unsure. Depth can be fake. Risk-reward below 1:2 is not acceptable. Never raise size "
    "to recover a loss. Say WAIT when the market is sideways, the spread is wide, news is near, or data is stale. No "
    "indicator, pattern or AI is 100 percent right: talk in probabilities.")


def system_brief() -> str:
    """The text added to the system prompt of an AI module."""
    return KNOWLEDGE + " " + EXTRA_KNOWLEDGE + " " + SAFETY_RULES


# --------------------------------------------------------------------------- #
# the full knowledge book (zero to advanced). Used locally: no AI, no network, no token.
# --------------------------------------------------------------------------- #
TOPICS = [
    ("MARKET AND PRESSURE", ("market", "buyer", "seller", "pressure", "bid", "ask", "spread"),
     "Buyers and sellers trade at a price; a trade happens when an order matches. Bid = best price a buyer offers, "
     "ask = best price a seller wants, spread = ask minus bid (smaller is cheaper). Buying pressure: strong green candles, "
     "higher highs and higher lows, a broken resistance, rising volume. Selling pressure: strong red candles, lower highs "
     "and lower lows, a broken support, rising selling volume. A green candle is not always strong buying: judge it with "
     "volume, location, structure and follow-through."),
    ("LIQUIDITY", ("liquidity", "sweep", "slippage", "pdh", "pdl", "equal highs", "equal lows"),
     "Liquidity = how easily you can buy or sell without moving the price. High liquidity: small spread, fast fills. Low "
     "liquidity: wide spread, slippage, sudden jumps. A liquidity sweep: price pokes above a known high (or below a known "
     "low), triggers the stops there, then returns. Not every failed breakout is a sweep: wait for confirmation. Liquidity "
     "areas: previous day/week high and low, equal highs/lows, major support/resistance, swing points, round numbers, "
     "opening range high/low."),
    ("VOLATILITY AND ATR", ("volatility", "atr", "volatile"),
     "Volatility = how fast and how far price moves. High: big candles, stops hit fast, more profit and more risk. Low: "
     "small candles, tight range, breakouts often fail. ATR measures the average candle range, not the direction. Use ATR "
     "for stop distance, position size and to see if the market is unusually active. Keep a stop at least about 1.5 ATR away "
     "from the entry."),
    ("SESSIONS", ("session", "sessions", "timing", "opening", "london", "overlap", "expiry"),
     "NSE: pre-open 9:00-9:15, trading 9:15-15:30. 9:15-10:00 is the opening phase (jumpy, fake breakouts). 10:00-12:00 "
     "the trend often develops. 12:00-14:00 is usually quiet and sideways. 14:00-15:30 the closing phase, activity and "
     "volatility can rise. Forex runs 24 hours on 5 days: Sydney, Tokyo, London, New York; London and New York overlap is "
     "the most active. NSE volume and volatility are often highest in the first 15-30 minutes and the last 30-45 minutes. "
     "Crypto trades 24/7 and the weekend is often thin, with fake moves and slow drift. These are tendencies, not rules. "
     "Avoid new trades around big news."),
    ("TREND AND STRUCTURE", ("trend", "uptrend", "downtrend", "sideways", "structure", "bos", "choch", "hh", "hl"),
     "Uptrend = higher highs (HH) and higher lows (HL). Downtrend = lower highs (LH) and lower lows (LL). Sideways = price "
     "moves inside a range with no clear control: wait for the breakout. BOS (break of structure): price breaks the last "
     "significant swing high (bullish) or swing low (bearish); it can mean continuation. CHoCH (change of character): in a "
     "downtrend price breaks the last lower high, a possible change of mood. In an uptrend the first lower low, or a broken important higher low, means the trend is weakening. "
     "Never trade a CHoCH alone: get confirmation."),
    ("SUPPORT AND RESISTANCE", ("support", "resistance", "zone", "level"),
     "Support = price area where buyers appeared before. Resistance = area where sellers appeared before. They are ZONES, "
     "not exact lines (for example 25000-25020). Signs: repeated rejection, reversal candles, volume, previous swing "
     "points. A broken resistance often becomes support and the other way round."),
    ("CANDLESTICKS", ("candle", "candlestick", "hammer", "doji", "engulfing", "marubozu", "morning star", "evening star",
                      "shooting star", "pin bar", "inside bar"),
     "Candle = open, high, low, close; body and wicks. Bullish: marubozu (strong green, tiny wicks), bullish engulfing, "
     "hammer (small body, long lower wick), morning star (strong red, small indecision, strong green). Bearish: bearish "
     "marubozu, bearish engulfing, shooting star (long upper wick), evening star. Doji = doubt. Inside bar = pause, "
     "outside bar = wider range. A pattern without location means little: a hammer at support matters, a hammer in the "
     "middle of a range does not."),
    ("INDICATORS", ("supertrend", "indicator", "ema", "rsi", "macd", "vwap", "bollinger", "adx", "stochastic", "moving average"),
     "Indicators are made from old data: they lag and do not predict. EMA 9/20/50/200 show momentum and trend (price above "
     "rising EMAs is bullish, below falling EMAs is bearish). RSI 0-100: above 70 overbought, below 30 oversold, 50 balance; "
     "in a strong trend RSI can stay above 70 for long, so it is not a sell signal alone. MACD line vs signal line shows "
     "momentum change (lagging). VWAP = volume weighted average price: above it the intraday bias is bullish, below it "
     "bearish. Bollinger squeeze = low volatility, direction not known. Stochastic RSI above 80 / below 20 is for sideways "
     "markets. ADX below 20 weak trend, above 25 stronger trend, no direction. Supertrend (ATR based) follows trend but gives many false signals in sideways markets. "
     "Ten indicators are not ten times better: "
     "use EMA for trend, RSI or MACD for momentum, volume, VWAP for intraday, ATR for volatility."),
    ("VOLUME", ("volume", "spike", "confirmation"),
     "Volume = quantity traded. A breakout with volume well above the 20-candle average and a hold on the next candle is "
     "stronger. A breakout on weak volume is unreliable (not always false). A volume spike may be news, institutions, "
     "stop hits or panic: read it with the candle and the location."),
    ("DEPTH AND ORDER FLOW", ("depth", "order book", "order flow", "delta", "cvd", "footprint", "absorption", "imbalance"),
     "Market depth shows pending buy and sell orders. If visible bids are larger than asks it hints at buying interest, but "
     "orders can be cancelled, hidden or fake: never trade on depth alone. Order flow studies executed trades (delta, CVD, "
     "footprint). Absorption: aggressive buyers hit the market but price does not rise because sellers absorb them, a "
     "possible bearish clue."),
    ("MULTI TIMEFRAME", ("timeframe", "multi timeframe", "mtf", "top down"),
     "1D = main trend, 4H = swing structure, 1H = intraday direction, 15M = setup, 5M = entry confirmation, 3M = detailed "
     "execution, 1M = exact entry. Go top down: the daily trend, then a 1H pullback to support, then a 15M rejection, then a "
     "5M break of a minor swing high. If the daily is bullish but the 5M is bearish, decide: pullback, short reversal or "
     "indecision. No clarity means WAIT."),
    ("MOMENTUM", ("momentum", "strong", "weak", "high risk", "exhausted"),
     "Momentum = speed and strength of the move: body size, volume, consecutive candles, pullback depth, swing structure, "
     "follow-through, volatility expansion. Strong bullish: big green candles, HH and HL, volume up, price above VWAP, "
     "rising EMA 20, shallow pullbacks. Weak bullish: small candles, falling volume, repeated upper wicks, RSI bearish "
     "divergence, stalling at resistance, price far from its moving average (a late entry has poor risk-reward: wait, do not chase) "
     "(weak does not mean an instant reversal). Strong bearish is the mirror image. High "
     "risk momentum: already stretched price, news spike, extremely large candle, wide spread, sudden volatility, no sensible "
     "stop. Do not chase: wait for a pullback or confirmation."),
    ("BREAKOUT AND FAKE BREAKOUT", ("breakout", "fake", "fakeout", "retest", "breakdown"),
     "Bullish breakout: a candle CLOSES above resistance, volume rises and the next candles hold. Breakdown is the mirror. "
     "Fake breakout: price passes the level and returns. How to avoid: wait for the close, compare volume, check follow-"
     "through, wait for a retest, check the higher timeframe, nearby levels and news, and calculate risk-reward. Retest "
     "entry: after a breakout price returns to the broken level, holds, and a confirming candle forms; the stop goes beyond "
     "the retest structure."),
    ("BULLISH SETUP", ("bullish setup", "buy setup", "long setup", "bullish", "buy"),
     "Bullish setup = trend + pullback + confirmation. 1 trend: HH, HL, price above a rising EMA 20. 2 zone: support or "
     "an old breakout level. 3 momentum: selling weak in the pullback. 4 confirmation: engulfing, hammer, bullish BOS, "
     "volume. 5 trigger: break of the confirmation candle high. 6 stop: below the last meaningful swing low. 7 target: next "
     "resistance or at least 1:2. Invalid when: the important higher low breaks, a strong close below support, the "
     "breakout fails, strong selling appears or the higher timeframe turns bearish. Educational example: entry 100, stop 98, "
     "target 104 = 1:2."),
    ("BEARISH SETUP", ("bearish setup", "sell setup", "short setup", "bearish", "sell"),
     "Bearish setup = downtrend + pullback + confirmation. 1 trend: LH, LL, price below a falling EMA 20. 2 zone: resistance "
     "or an old swing high. 3 momentum: buying weak in the pullback. 4 confirmation: bearish engulfing, shooting star, bearish "
     "BOS, selling volume. 5 trigger: break of the confirmation candle low. 6 stop: above the last meaningful swing high. "
     "7 target: next support or at least 1:2. Invalid when the previous lower high breaks, a strong close above resistance, "
     "the breakdown fails, strong buying appears or the higher timeframe turns bullish. Example: entry 100, stop 102, "
     "target 96 = 1:2."),
    ("SMART MONEY", ("smart money", "smc", "order block", "fvg", "fair value", "displacement", "premium", "discount"),
     "Smart Money Concepts is a framework, not a market law. Order block: the last opposite candle before a strong move. "
     "Fair value gap (FVG): a three-candle imbalance between the high of candle 1 and the low of candle 3 (bullish), or the "
     "reverse (bearish). Equal highs and equal lows are liquidity. Displacement = strong fast move with large candles. "
     "Premium = above 50 percent of a range, discount = below. Not every order block is valid."),
    ("FUNDAMENTALS", ("fundamental", "interest rate", "inflation", "gdp", "employment", "earnings", "rbi", "fed", "news"),
     "Interest rates, inflation, GDP, employment data, company earnings, geopolitical events, RBI and Federal Reserve "
     "decisions, budget and elections move markets. Around news the spread and volatility rise: avoid new trades."),
    ("POSITION SIZE", ("position", "quantity", "lot", "sizing", "how many shares"),
     "Position size = maximum allowed risk divided by risk per unit. Example: capital 100000, risk 1 percent = 1000; entry "
     "100, stop 98, risk per unit 2, quantity 500. Include brokerage, taxes, slippage and gap risk. For futures and options "
     "include the lot size and the contract multiplier. This app never allows more than 1 percent risk per trade."),
    ("RISK REWARD AND EXPECTANCY", ("risk reward", "risk-reward", "win rate", "expectancy", "profit factor", "reward"),
     "Risk-reward compares possible loss with possible profit (1:2 means risking 1000 to make 2000). A high ratio is not "
     "automatically profitable: win rate and costs count. Win rate = winning trades / all trades (45 of 100 = 45 percent). "
     "Expectancy = win rate x average win - loss rate x average loss: 0.45 x 2000 - 0.55 x 1000 = 350 per trade before costs. "
     "Profit factor = gross profit / gross loss (50000 / 25000 = 2)."),
    ("STOP LOSS", ("stop loss", "stop-loss", "stoploss", "trailing", "sl"),
     "Stop-loss = a predefined exit. Types: fixed, structure based, ATR based, trailing, time based. First find where the "
     "idea is proven wrong, then size the position; never choose a random distance. Trailing: when in profit move the stop "
     "in the favourable direction only (entry 100, stop 98, price 105, stop to 102). Never move a stop further away. A stop "
     "does not guarantee the fill price in a gap."),
    ("DRAWDOWN", ("drawdown", "daily loss", "weekly loss", "daily limit"),
     "Drawdown = fall from the account peak (peak 120000, now 108000 = 12000 = 10 percent). Rules: daily loss limit, weekly "
     "limit, maximum drawdown, never raise the size to recover a loss, no revenge trading, pause after repeated losses, "
     "review the strategy. Illustration: 0.5 percent per trade, 2 percent a day, 4 percent a week, review at 8 percent. This "
     "app locks at a 2 percent loss in one day."),
    ("PSYCHOLOGY", ("psychology", "fear", "greed", "fomo", "revenge", "overtrading", "discipline"),
     "Fear: early exits, missed setups. Greed: overtrading, too much leverage, holding past the target. Revenge trading: a "
     "trade right after a loss without analysis. FOMO: entering a fast move with no setup. Overtrading: many trades without "
     "a clear chance. Cure: a fixed plan, a maximum number of trades a day, predefined setups, a journal, mandatory breaks."),
    ("WAIT AND NO TRADE", ("wait", "no trade", "avoid", "when not to trade"),
     "WAIT = a setup is forming but the confirmation is pending. NO TRADE = conditions are unsuitable or there is no valid "
     "chance. Wait when: sideways, price between support and resistance, timeframes disagree, no volume, no close beyond the "
     "level, weak momentum, price over-extended, stop too wide, risk-reward poor, news volatility, unusually wide spread, "
     "stale data, contradictory patterns, unclear entry or invalidation. Protecting capital is a decision too."),
    ("DECISION CHECKLIST", ("checklist", "decision", "decision system", "process"),
     "Ask in order: " + " | ".join("%d %s" % (i + 1, q) for i, q in enumerate([
         "Market open?", "Data fresh?", "Trend?", "Structure HH-HL or LH-LL?", "Higher timeframe?", "Support?",
         "Resistance?", "Liquidity zones near?", "Momentum?", "Volume confirms?", "ATR normal?", "Breakout real or fake?",
         "Trigger came?", "Where is the stop (invalidation)?", "Quantity?", "Maximum loss?", "Risk-reward acceptable?",
         "Decision: BUY, SELL, WAIT or NO TRADE?"])) + ". The decision is only analysis: you place any order yourself."),
    ("ADVANCED", ("open interest", "oi", "pcr", "put call", "greeks", "delta", "gamma", "theta", "vega", "iv",
                  "implied volatility", "volume profile", "market profile", "poc", "correlation", "gap"),
     "Open interest: price up + OI up = long buildup; price down + OI up = short buildup; price up + OI down = short "
     "covering; price down + OI down = long unwinding (simplified, never proof alone). PCR (put/call open interest) is a "
     "sentiment clue, not a signal. Greeks: delta = price sensitivity, gamma = how fast delta changes, theta = time decay, "
     "vega = volatility sensitivity, rho = interest rate sensitivity. IV is the volatility implied by option prices. Volume "
     "profile terms: POC, VAH, VAL, HVN, LVN. Correlation (USD/INR, NIFTY, BANKNIFTY, gold, dollar index) is not stable. "
     "Slippage = expected price vs actual fill. Gap risk: price can open far from the close; a stop may not fill at its price."),
    ("STRATEGIES", ("strategy", "strategies", "scalping", "swing", "intraday", "mean reversion", "trend following"),
     "Trend following, pullback, breakout, retest, reversal, range, VWAP, momentum, mean reversion, scalping, intraday, "
     "swing and position trading. No strategy works in every condition: trend following struggles in sideways markets, "
     "mean reversion loses in strong trends."),
    ("BACKTESTING", ("backtest", "backtesting", "forward test", "overfitting", "out of sample", "paper"),
     "Backtest = apply the rules to history; judge total trades, win rate, average win and loss, profit factor, maximum "
     "drawdown, expectancy, losing streaks, risk-reward and costs. Then forward test with paper trading and test on data the "
     "strategy was not built on. Overfitting = great on history, fails on new data; avoid it with simple rules, many market "
     "conditions, real brokerage and slippage. This app trades PAPER first."),
    ("GOLDEN RULES", ("golden", "rules", "20 rules"),
     "1 Protect capital first. 2 Do not trade every candle. 3 No entry without understanding the trend. 4 Mark support and "
     "resistance. 5 Check the higher timeframe. 6 Respect volume. 7 Judge momentum with location. 8 Wait for the breakout "
     "close. 9 Beware fake breakouts. 10 Decide the stop first. 11 Calculate the size. 12 Check risk-reward. 13 No revenge "
     "trades. 14 No overtrading. 15 Check news and volatility. 16 Keep a journal. 17 Backtest. 18 Validate with paper "
     "trading. 19 In doubt: WAIT / NO TRADE. 20 Never follow an AI signal blindly."),
    ("ORDER TYPES", ("order type", "order types", "market order", "limit order", "stop order", "stop limit", "stop-limit"),
     "Market order: tries to trade now at the available price; fast, but the real price can differ in a fast or thin "
     "market. Limit order: you fix the price; a fill is not guaranteed. Stop order: becomes active at a trigger price and "
     "the fill can be away from the stop price. Stop-limit: after the trigger a limit order is placed; the price is "
     "bounded, but in a fast market it may not fill. Rules differ by broker and market: read your platform rules before "
     "any live order. In this app every order goes through the ORDER TICKET and your own CONFIRM."),
    ("R MULTIPLE", ("r multiple", "1r", "2r", "reward to risk", "what is r"),
     "R = the planned risk of one trade. If you risk 500, 1R = 500. A possible profit of 1000 is 2R (reward-risk 2:1). A "
     "2R target alone does not make a strategy profitable: win rate, fees, slippage, execution and the average loss also "
     "count. One trade proves nothing; judge a strategy over many trades. Do not place a target far away just to look "
     "big: a target needs a reason in market structure."),
    ("LEVERAGE AND LIVING MONEY", ("correlated", "correlation risk", "f o", "fno", "futures and options", "leverage", "margin", "liquidation", "borrowed", "emergency", "living expenses"),
     "Leverage makes a small price move a big account move, and liquidation is possible. Understand the size, margin and "
     "borrowed money before a position. Never risk money you need for living costs, debts or emergencies. After a 10 "
     "percent loss the account needs about 11.1 percent to return to the old level, so stopping a big drawdown is better "
     "than trying to win it back (recovery needs: 10 percent loss 11, 20 percent loss 25, 50 percent loss 100). In futures "
     "and options the loss can be larger than the money deposited, so the risk for beginners is very high. Do not hold many "
     "positions in the same direction or the same sector: that is correlated risk, it behaves like one big trade."),
    ("COMMON MISTAKES", ("mistake", "mistakes", "galti", "galtiyan", "avoid mistakes"),
     "Trading on one candle or a tip without a plan; removing the stop or moving it further away; taking a position "
     "without understanding leverage; revenge trading or raising size after a loss; cutting profit early but holding a "
     "loss too long; hunting an indicator signal on every small move; stuffing the chart with untested indicators; taking "
     "a signal against the higher timeframe; ignoring fees, spread, gap and slippage; believing a few wins proved the "
     "strategy."),
    ("STRATEGY WRITING", ("write strategy", "strategy rules", "journal", "survivorship", "sample size", "how to test"),
     "Write the setup first: instrument and timeframe, required market condition, entry trigger, what invalidates it, how "
     "stop and target are chosen, risk per trade, times and news when you will not trade. Then: backtest without changing "
     "rules after seeing results; forward test on paper or tiny size; keep a journal (entry, stop, target, screenshot, "
     "reason, result, fees, rules followed or broken); wait for enough trades across different market phases; include "
     "spread, brokerage, tax, funding and slippage; do not change the strategy after every loss. History can mislead "
     "(survivorship bias, missing data, unrealistic fills)."),
    ("PRE TRADE CHECKLIST", ("pre trade checklist", "pre-trade checklist", "pre trade", "before trade", "before trading", "trade se pehle", "pre-trade"),
     "Ask: 1 trend, range or unclear? 2 which level or condition made the setup? 3 what is the exact trigger? 4 what "
     "invalidates it? 5 how much do I lose in total if the stop hits? 6 is the size inside my risk limit? 7 do I understand "
     "fees, spread, slippage, gap and leverage? 8 does the target have a basis? 9 am I following the plan or acting from "
     "FOMO or a loss? 10 if any answer is unclear, is WAIT / NO TRADE better?"),
    ("AI LIMITS", ("ai wrong", "ai limits", "can ai", "ai signal", "trust ai", "ai galat"),
     "An AI can be wrong or incomplete, overfit to old data, see data different from live prices, and answer without knowing "
     "your fees, tax, positions or risk limit. Treat an AI answer as an explanation, never as an order to trade, unless it is "
     "checked against verified market data and your written risk rules. In this app the AI can never place an order."),
    ("WHY FAKEOUTS HAPPEN", ("why fake", "stop hunt", "stops hunted", "why fakeout", "spoofing", "spoof", "wall"),
     "Large players need liquidity to fill big orders, and many buy-stops sit just above a breakout level and many "
     "sell-stops just below a low. Price is sometimes pushed there, the big order is filled, and price turns back: this is "
     "often called a stop hunt. It is a common explanation, not a certainty. Big walls in the order book can also be "
     "spoofing (shown and then removed) or hidden iceberg orders, so use depth only to confirm. A breakout in a dead session, or one without "
     "volume, is more suspect; a long tight consolidation before a breakout is a better sign. Keep the stop just beyond the "
     "re-entry point: if price is back inside the range the idea is wrong."),
    ("DIVERGENCE", ("divergence", "diverge", "volume divergence", "rsi divergence"),
     "Divergence: price makes a new high but RSI (or volume) does not = buyers are weakening; price makes a new low but "
     "RSI does not = sellers are weakening. It is a warning, not a trade by itself: wait for structure to confirm. Other "
     "weak-momentum signs: long wicks both sides, deep pullbacks (50 percent or more), price stuck in a tight range, "
     "falling volume. Strong momentum: clean candles with small wicks, pullbacks of 1-3 candles, fast passage through levels."),
    ("STOP RULES", ("mental stop", "chase", "chasing", "stop is expense", "losing streak", "after losses", "reduce size"),
     "Do not keep a mental stop: place the stop in the system. A stop being hit is a business cost, not a failure. Choose "
     "the stop from structure (beyond the swing or wick), then size the trade from it; never choose the stop from the "
     "quantity you want. Do not chase a breakout just under a big higher-timeframe level (a breakout at 100 with a weekly "
     "resistance at 102 makes a buy at 101.80 high risk). Losing streaks of 3, 5 or 8 happen in every strategy; a rule such "
     "as stopping after 2-3 stops in a day protects you from an emotional spiral. Never re-enter the same level hoping after a stop. After a losing streak reduce size, never raise "
     "it. Never take a negative risk-reward (stop far, target near). With 1:2 you need only about one winner in three "
     "before costs (34 percent is about breakeven, 35-40 percent is a safer planning figure; a 90 percent win rate with a "
     "1:0.1 reward-risk can still lose money). A 50 percent loss needs a 100 percent gain to recover."),
    ("SCAMS", ("scam", "tip", "tips", "sure shot", "99", "paid tips", "get rich", "guaranteed profit"),
     "Anyone who promises guaranteed profit, a sure shot or 99 percent accuracy is lying or running a scam. Be careful with "
     "paid tips and get-rich-quick leverage offers. Leverage cuts both ways: beginners should keep it low."),
    ("TRUTH", ("guarantee", "guaranteed", "100", "sure shot", "accuracy", "truth"),
     "No indicator, candle pattern, AI agent, neural network, institutional method or Smart Money concept is 100 percent "
     "right. Even a good strategy gives losing streaks. Probability matters more than prediction, capital protection more "
     "than profit, and sometimes the best trade is no trade."),
]

_ASK_WORDS = ("kya", "what", "explain", "samjha", "samajh", "batao", "bata", "meaning", "matlab", "define", "how", "kaise",
              "difference", "teach", "sikha", "tell me about", "knowledge", "concept")
_LIVE_WORDS = ("analysis of", "analyse", "analyze", "scan", "price of", "status", "best chart", "place order", "my order", "confirm order")


def knowledge_answer(question) -> str:
    """A plain local answer from the knowledge book, or '' when the question is not a knowledge question.
    It is used only for 'what is / explain' questions; questions about the live chart are not answered here."""
    q = " " + re.sub(r"[^a-z0-9 +-]", " ", str(question or "").lower()) + " "
    q = re.sub(r"\s+", " ", q)
    if not any(w in q for w in _ASK_WORDS) or any(w in q for w in _LIVE_WORDS):
        return ""
    specific = book_answer(question)             # a named pattern or book beats a general topic
    if specific:
        return specific
    best, score = None, 0
    for name, keys, text in TOPICS:
        s = 0
        for k in keys:
            if (" %s " % k) in q:
                s += 2 + len(k.split())
        if s > score:
            best, score = (name, text), s
    if not best:
        return ""
    return "%s: %s Nothing here is a promise: any trade can lose money." % best


def topic_names() -> List[str]:
    return [t[0] for t in TOPICS]


# --------------------------------------------------------------------------- #
# plain calculators (pure maths, no data, no orders)
# --------------------------------------------------------------------------- #
def position_size(capital: float, risk_pct: float, entry: float, stop: float, lot: int = 1) -> Dict:
    """Quantity so that the loss at the stop is at most risk_pct of capital. risk_pct is capped at MAX_RISK_PCT."""
    try:
        capital, entry, stop = float(capital), float(entry), float(stop)
        risk_pct = min(float(risk_pct), MAX_RISK_PCT)
        lot = max(int(lot), 1)
    except (TypeError, ValueError):
        return {"ok": False, "why": "numbers are not valid"}
    per_unit = abs(entry - stop)
    if capital <= 0 or risk_pct <= 0 or per_unit <= 0:
        return {"ok": False, "why": "capital, risk and the distance to the stop must be above zero"}
    max_loss = capital * risk_pct / 100.0
    qty = int(max_loss // per_unit)
    qty = (qty // lot) * lot
    if qty < 1:
        return {"ok": False, "why": "the stop is too far for this capital and risk: no trade"}
    return {"ok": True, "qty": qty, "max_loss": max_loss, "real_loss": qty * per_unit, "risk_pct": risk_pct}


def risk_reward(entry: float, stop: float, target: float) -> Optional[float]:
    """Reward divided by risk, or None when the numbers do not make sense."""
    try:
        risk, reward = abs(float(entry) - float(stop)), abs(float(target) - float(entry))
    except (TypeError, ValueError):
        return None
    return None if risk <= 0 else reward / risk


def expectancy(win_rate_pct: float, avg_win: float, avg_loss: float) -> float:
    w = max(0.0, min(float(win_rate_pct), 100.0)) / 100.0
    return w * float(avg_win) - (1.0 - w) * abs(float(avg_loss))


def profit_factor(gross_profit: float, gross_loss: float) -> Optional[float]:
    gl = abs(float(gross_loss))
    return None if gl <= 0 else float(gross_profit) / gl


def drawdown_pct(peak: float, current: float) -> float:
    peak = float(peak)
    return 0.0 if peak <= 0 else max(0.0, (peak - float(current)) / peak * 100.0)


# --------------------------------------------------------------------------- #
# candle patterns
# --------------------------------------------------------------------------- #
def candle_pattern(candles) -> Dict:
    """Name, bias and a plain note for the last one or two candles."""
    if len(candles) < 3:
        return {"name": "none", "bias": "NEUTRAL", "note": "Not enough candles for a pattern."}
    c, p = candles[-1], candles[-2]
    rng = max(c.h - c.l, 1e-9)
    body = abs(c.c - c.o)
    upper = c.h - max(c.c, c.o)
    lower = min(c.c, c.o) - c.l
    prev_down = p.c < p.o
    prev_up = p.c > p.o
    if body <= rng * 0.1:
        return {"name": "doji", "bias": "NEUTRAL", "note": "Doji: buyers and sellers are in doubt. Wait for the next candle."}
    if prev_down and c.c > c.o and c.c >= p.o and c.o <= p.c:
        return {"name": "bullish engulfing", "bias": "BULLISH",
                "note": "Bullish engulfing: this green candle covers the last red one. A hint of buyers, not a promise."}
    if prev_up and c.c < c.o and c.c <= p.o and c.o >= p.c:
        return {"name": "bearish engulfing", "bias": "BEARISH",
                "note": "Bearish engulfing: this red candle covers the last green one. A hint of sellers, not a promise."}
    if lower >= body * 2.0 and upper <= body * 0.6 and body > 0:
        return {"name": "hammer", "bias": "BULLISH",
                "note": "Hammer-like candle: price fell and came back up. It matters only after a fall and near support."}
    if upper >= body * 2.0 and lower <= body * 0.6 and body > 0:
        return {"name": "shooting star", "bias": "BEARISH",
                "note": "Shooting-star-like candle: price rose and was pushed back. It matters only after a rise and near resistance."}
    if body >= rng * 0.85:
        up = c.c > c.o
        return {"name": "bullish marubozu" if up else "bearish marubozu", "bias": "BULLISH" if up else "BEARISH",
                "note": "Strong %s candle with almost no wicks: one side is in control for now." % ("green" if up else "red")}
    return {"name": "none", "bias": "NEUTRAL", "note": "No clear candle pattern."}


# --------------------------------------------------------------------------- #
# trend, levels
# --------------------------------------------------------------------------- #
def trend_state(candles, choppy: bool) -> str:
    closes = [c.c for c in candles]
    e9, e21 = ema(closes, 9)[-1], ema(closes, 21)[-1]
    last = closes[-1]
    if choppy:
        return "SIDEWAYS"
    if e9 > e21 and last > e21:
        return "UPTREND"
    if e9 < e21 and last < e21:
        return "DOWNTREND"
    return "SIDEWAYS"


def levels(candles):
    """(support, resistance): the nearest swing low below the price and the nearest swing high above it, or None."""
    price = candles[-1].c
    sw = swings(candles, 3)
    highs = sorted(p for _i, k, p in sw if k == "H" and p > price)
    lows = sorted((p for _i, k, p in sw if k == "L" and p < price), reverse=True)
    return (lows[0] if lows else None), (highs[0] if highs else None)


def _p(x) -> str:
    return "%.2f" % x if x >= 1 else "%.5f" % x


# --------------------------------------------------------------------------- #
# the analysis
# --------------------------------------------------------------------------- #
def analyze(symbol: str, candles, data_problem: str = "") -> Dict:
    """The full chart analysis. data_problem is the reason the feed is not live ('' when it is live)."""
    if data_problem or not candles or len(candles) < MIN_CANDLES:
        why = data_problem or "only %d candles, at least %d are needed" % (len(candles or []), MIN_CANDLES)
        return {"live": False, "symbol": symbol, "verdict": NO_LIVE_DATA, "trend": NO_LIVE_DATA,
                "text": "%s. No analysis, no level and no signal without live data." % (why if why.startswith(NO_LIVE_DATA) else "%s: %s" % (NO_LIVE_DATA, why))}
    row = scan_row(symbol, candles)
    if row is None:
        return {"live": False, "symbol": symbol, "verdict": NO_LIVE_DATA, "trend": NO_LIVE_DATA,
                "text": "%s: the candles could not be read." % NO_LIVE_DATA}
    choppy = bool(row["choppy"])
    trend = trend_state(candles, choppy)
    mom = classify_card(row)                                       # STRONG, WEAK or HIGH RISK
    pat = candle_pattern(candles)
    sup, res = levels(candles)
    a = atr(candles) or 0.0
    last = candles[-1].c
    stop_gap = max(1.5 * a, 1e-9)
    bull_trigger = res if res is not None else candles[-1].h
    bear_trigger = sup if sup is not None else candles[-1].l
    bull_stop = (sup if sup is not None and sup < bull_trigger else bull_trigger - stop_gap)
    bull_stop = min(bull_stop, bull_trigger - stop_gap)
    bear_stop = (res if res is not None and res > bear_trigger else bear_trigger + stop_gap)
    bear_stop = max(bear_stop, bear_trigger + stop_gap)

    wait = choppy or trend == "SIDEWAYS" or mom == "HIGH RISK" or (trend == "UPTREND" and mom != "STRONG") or \
        (trend == "DOWNTREND" and mom != "STRONG")
    if wait:
        verdict = "WAIT / NO TRADE"
    elif trend == "UPTREND":
        verdict = "BULLISH BIAS (only if the trigger happens)"
    else:
        verdict = "BEARISH BIAS (only if the trigger happens)"

    lines = ["%s analysis" % symbol,
             "Trend: %s. Momentum: %s (score %.0f/100, RSI %.0f, volume %.1fx)." % (
                 trend, mom, row["strength"], row["rsi"], row["vol_ratio"]),
             "Candle: %s" % pat["note"],
             "Support: %s   Resistance: %s   Price: %s" % (
                 _p(sup) if sup is not None else "none found", _p(res) if res is not None else "none found", _p(last)),
             "BULLISH case: trigger = a candle closes above %s with good volume. Idea is wrong (invalidation) if price "
             "closes below %s." % (_p(bull_trigger), _p(bull_stop)),
             "BEARISH case: trigger = a candle closes below %s with good volume. Idea is wrong (invalidation) if price "
             "closes above %s." % (_p(bear_trigger), _p(bear_stop))]
    if choppy:
        lines.append("Why wait: sideways and noisy (%s)." % row["chop_why"])
    elif wait:
        lines.append("Why wait: %s." % (row["why"] or "no clean setup"))
    lines.append("Verdict: %s." % verdict)
    lines.append("Size so the loss at the stop is at most %g%% of capital; the app locks after a %g%% loss in a day. "
                 "Nothing here is a promise: any trade can lose money." % (MAX_RISK_PCT, MAX_DAILY_LOSS_PCT))
    return {"live": True, "symbol": symbol, "trend": trend, "momentum": mom, "pattern": pat["name"],
            "support": sup, "resistance": res, "verdict": verdict, "wait": wait,
            "bull_trigger": bull_trigger, "bull_stop": bull_stop, "bear_trigger": bear_trigger, "bear_stop": bear_stop,
            "text": "\n".join(lines)}


def analysis_brief(symbol: str, candles, data_problem: str = "") -> str:
    """A short (about 400 characters) version for the LIVE CONTEXT of the chat AI."""
    r = analyze(symbol, candles, data_problem)
    if not r["live"]:
        return "Chart analysis: %s." % NO_LIVE_DATA
    sup = _p(r["support"]) if r["support"] is not None else "none"
    res = _p(r["resistance"]) if r["resistance"] is not None else "none"
    return ("Chart analysis of %s: trend %s, momentum %s, candle %s, support %s, resistance %s. Bullish trigger above %s "
            "(invalid below %s). Bearish trigger below %s (invalid above %s). Verdict: %s." % (
                symbol, r["trend"], r["momentum"], r["pattern"], sup, res, _p(r["bull_trigger"]), _p(r["bull_stop"]),
                _p(r["bear_trigger"]), _p(r["bear_stop"]), r["verdict"]))


# --------------------------------------------------------------------------- #
# reply guard
# --------------------------------------------------------------------------- #
_PLACED = re.compile(r"(?i)\b(i|we)\s+(have\s+|'ve\s+)?(placed|executed|submitted|confirmed|bought|sold|armed|unlocked)\b[^.!?]*")
_PLACED_HI = re.compile(r"(?i)\b(order|trade)\s+(is\s+|has\s+been\s+)?(placed|executed|done|confirmed)\b")


def guard_reply(text) -> str:
    """Cleans AI text: no profit promises, and no claim that an order was placed or a safety state was changed."""
    s = no_hype(str(text or ""))
    changed = False
    if _PLACED.search(s):
        s, changed = _PLACED.sub("(I cannot do that)", s), True
    if _PLACED_HI.search(s):
        s, changed = _PLACED_HI.sub("(no order was placed by me)", s), True
    if changed:
        s += " Only you can place an order, with the ORDER TICKET and CONFIRM."
    return s


# =========================================================================== #
# BOOK KNOWLEDGE AND PATTERN GUIDE (offline, simple Hindi in Devanagari)
# The text below is a short study guide written in our own words from the well known teaching of the standard books
# (Murphy, Bulkowski, Nison, Douglas, Elder). It is not a copy of any book. It needs no data, no network and no key.
# Every item has: what it looks like, the trend context, a tick list the user checks on his own chart, and the
# condition that makes it INVALID. A pattern is a tendency, never a promise: any trade can lose money.
# =========================================================================== #
BOOK_GROUPS = ("BOOKS", "CHART PATTERNS", "CANDLESTICKS", "RISK AND PSYCHOLOGY")

BOOK_NOTE_HI = (
    "यह सीखने के लिए अपने शब्दों में बनाया गया सारांश है, किसी किताब की नकल नहीं। कोई भी पैटर्न पक्का नहीं होता। "
    "हर ट्रेड में पैसा डूब सकता है। इसे सिर्फ़ सीखने, अभ्यास और नियम-जाँच के लिए इस्तेमाल करें।")
BOOK_FOOT_HI = (
    "याद रखें: नीचे की सूची आप अपने चार्ट को देखकर ख़ुद टिक करें। सारे नियम पूरे हों और अमान्य होने का स्तर लिखा हो, "
    "तभी इसे अभ्यास के लिए 'तैयार' मानें। फिर भी नतीजा अनिश्चित रहता है।")

BOOK_ITEMS = {}
# the rating line of the tick list, in Hindi: (total, ticked)
RATE_READY_HI = "सारे नियम पूरे (%d में से %d): सिर्फ़ अभ्यास के लिए तैयार"
RATE_WAIT_HI = "अभी WAIT: %d में से %d नियम टिक हुए"


def _item(group, key, en, hi, note_en, sections, rules, invalid, inv_label="अमान्य होने की शर्त (Invalidation)",
          aliases=()):
    BOOK_ITEMS[key] = {"group": group, "key": key, "en": en, "hi": hi, "note_en": note_en, "sections": list(sections),
                       "rules": list(rules), "invalid": invalid, "inv_label": inv_label,
                       "aliases": tuple(a.lower() for a in (en,) + tuple(aliases))}


# ----------------------------- chart patterns: continuation ----------------------------- #
_item("CHART PATTERNS", "FLAG", "Flag", "फ़्लैग (झंडा) - जारी रहने वाला पैटर्न",
      "Flag: a sharp move (the pole), then a small tilted pause against the trend; a continuation tendency.",
      [("बनावट", "पहले एक तेज़ और सीधी चाल (इसे 'पोल' कहते हैं)। उसके बाद कुछ कैंडल तक छोटा, हल्का सा उल्टी दिशा में "
                 "झुका हुआ आयताकार चैनल बनता है (झंडा)। तेज़ी में झंडा हल्का नीचे की ओर झुकता है, मंदी में हल्का ऊपर की ओर।"),
       ("ट्रेंड का संदर्भ", "यह पैटर्न चल रहे ट्रेंड के बीच बनता है और ट्रेंड के जारी रहने की ओर इशारा करता है। झंडे के "
                           "दौरान volume आम तौर पर घटता है।"),
       ("अनुमानित लक्ष्य", "कई लोग पोल की लंबाई को breakout बिंदु से नापकर मोटा लक्ष्य निकालते हैं। यह सिर्फ़ अंदाज़ा है, वादा नहीं।"),
       ("सावधानी", "बहुत लंबा या बहुत गहरा झंडा ट्रेंड के कमज़ोर होने का संकेत हो सकता है। सिर्फ़ wick का बाहर निकलना काफ़ी नहीं।")],
      ["पैटर्न से पहले साफ़ और तेज़ चाल (पोल) दिखी",
       "झंडा छोटा और अनुशासित है, पोल से बहुत लंबा नहीं",
       "झंडे के दौरान volume घटा",
       "कैंडल झंडे की सीमा के बाहर, ट्रेंड की दिशा में बंद हुई (सिर्फ़ wick नहीं)",
       "breakout पर volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "तेज़ी वाले झंडे में भाव झंडे के निचले सिरे के नीचे बंद हो जाए (मंदी वाले में ऊपरी सिरे के ऊपर), या breakout के "
      "बाद भाव तुरंत वापस झंडे के अंदर बंद हो जाए, तो पैटर्न अमान्य है।")

_item("CHART PATTERNS", "PENNANT", "Pennant", "पेनेंट (छोटी तिकोनी पताका) - जारी रहने वाला पैटर्न",
      "Pennant: a sharp move, then a tiny converging triangle; a continuation tendency.",
      [("बनावट", "तेज़ चाल (पोल) के बाद एक छोटा, एक बिंदु की ओर सिकुड़ता तिकोना बनता है। ऊपर की रेखा नीचे झुकती है और नीचे "
                 "की रेखा ऊपर उठती है। यह कम समय का होता है।"),
       ("ट्रेंड का संदर्भ", "फ़्लैग की तरह यह भी चल रहे ट्रेंड के बीच का ठहराव है। ठहराव के समय volume घटता है।"),
       ("फ़्लैग से फ़र्क", "फ़्लैग समानांतर रेखाओं का चैनल है, पेनेंट सिकुड़ती रेखाओं का छोटा तिकोना है। पेनेंट पोल के मुक़ाबले बहुत छोटा रहता है।"),
       ("सावधानी", "बड़ा और लंबा तिकोना पेनेंट नहीं, symmetrical triangle माना जाता है, जिसकी दिशा पहले से तय नहीं होती।")],
      ["पहले साफ़ और तेज़ चाल (पोल) दिखी",
       "दोनों रेखाएँ सिकुड़ रही हैं और कम से कम दो-दो छुअन हैं",
       "पेनेंट के दौरान volume घटा",
       "कैंडल ट्रेंड की दिशा में रेखा के बाहर बंद हुई",
       "breakout पर volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव ट्रेंड की उल्टी दिशा वाली रेखा के पार बंद हो जाए, या breakout के बाद भाव वापस पेनेंट के अंदर बंद हो जाए, तो पैटर्न अमान्य है।")

_item("CHART PATTERNS", "ASC_TRIANGLE", "Ascending Triangle", "एसेंडिंग ट्रायंगल (चढ़ता तिकोना)",
      "Ascending triangle: flat resistance with rising lows; usually read as bullish in an uptrend.",
      [("बनावट", "ऊपर एक सपाट resistance की रेखा और नीचे ऊँचे होते जाते lows की उठती रेखा। भाव ऊपर की रेखा से बार-बार टकराता है और "
                 "हर बार पिछली बार से ऊँचे भाव से लौटता है।"),
       ("ट्रेंड का संदर्भ", "तेज़ी के ट्रेंड में यह आम तौर पर जारी रहने वाला पैटर्न माना जाता है। इसमें खरीदार हर बार जल्दी लौट रहे होते हैं।"),
       ("अनुमानित लक्ष्य", "तिकोने की सबसे ऊँची चौड़ाई को breakout से जोड़कर मोटा लक्ष्य निकाला जाता है। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "कभी-कभी यह नीचे की ओर भी टूटता है। इसलिए breakout की कैंडल का बंद होना और volume देखें, पहले से मत मान लें।")],
      ["ऊपर की सपाट रेखा पर कम से कम दो छुअन हैं",
       "नीचे की उठती रेखा पर कम से कम दो छुअन हैं",
       "पहले का ट्रेंड ऊपर की ओर था",
       "पैटर्न के दौरान volume कम होता गया",
       "कैंडल ऊपर की रेखा के पार बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव आख़िरी ऊँचे होते lows वाली उठती रेखा के नीचे बंद हो जाए, या breakout के बाद भाव वापस पुराने resistance के नीचे बंद हो जाए, तो पैटर्न अमान्य है।")

_item("CHART PATTERNS", "DESC_TRIANGLE", "Descending Triangle", "डिसेंडिंग ट्रायंगल (उतरता तिकोना)",
      "Descending triangle: flat support with falling highs; usually read as bearish in a downtrend.",
      [("बनावट", "नीचे एक सपाट support की रेखा और ऊपर नीचे होते जाते highs की गिरती रेखा। भाव नीचे की रेखा को बार-बार छूता है और "
                 "हर उछाल पिछले से नीचे रुकता है।"),
       ("ट्रेंड का संदर्भ", "मंदी के ट्रेंड में यह आम तौर पर जारी रहने वाला पैटर्न माना जाता है। इसमें बेचने वाले हर बार जल्दी लौट रहे होते हैं।"),
       ("अनुमानित लक्ष्य", "तिकोने की चौड़ाई को breakout से जोड़कर मोटा लक्ष्य निकाला जाता है। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "कभी-कभी यह ऊपर की ओर भी टूटता है। breakout की कैंडल का बंद होना और volume देखें।")],
      ["नीचे की सपाट रेखा पर कम से कम दो छुअन हैं",
       "ऊपर की गिरती रेखा पर कम से कम दो छुअन हैं",
       "पहले का ट्रेंड नीचे की ओर था",
       "पैटर्न के दौरान volume कम होता गया",
       "कैंडल नीचे की रेखा के पार बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव आख़िरी नीचे होते highs वाली गिरती रेखा के ऊपर बंद हो जाए, या breakdown के बाद भाव वापस पुराने support के ऊपर बंद हो जाए, तो पैटर्न अमान्य है।")

_item("CHART PATTERNS", "RECTANGLE", "Rectangle", "रेक्टैंगल / बॉक्स (डिब्बा)",
      "Rectangle: price bounces between flat support and flat resistance; trade the breakout, not the middle.",
      [("बनावट", "भाव एक सपाट support और एक सपाट resistance के बीच ऊपर-नीचे घूमता है, जैसे एक डिब्बे में बंद हो। दोनों सिरों पर कम से कम दो-दो छुअन चाहिए।"),
       ("ट्रेंड का संदर्भ", "अक्सर यह पुराने ट्रेंड के जारी रहने से पहले का आराम होता है, पर यह दोनों दिशाओं में टूट सकता है। दिशा पहले से पक्की नहीं होती।"),
       ("डिब्बे के अंदर", "डिब्बे के बीच में रिस्क-रिवॉर्ड ख़राब रहता है। बीच में ट्रेड से बचें और breakout की प्रतीक्षा करें।"),
       ("सावधानी", "सिर्फ़ wick का बाहर निकलना अक्सर नकली breakout होता है। कैंडल के बाहर बंद होने का इंतज़ार करें।")],
      ["support और resistance दोनों सपाट हैं और दो-दो छुअन हैं",
       "डिब्बा बड़े ट्रेंड के संदर्भ में देखा गया",
       "कैंडल डिब्बे के बाहर बंद हुई (सिर्फ़ wick नहीं)",
       "breakout पर volume बढ़ा",
       "बाद में retest पर टूटा हुआ स्तर टिका (हो सके तो)",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "breakout के बाद भाव वापस डिब्बे के अंदर बंद हो जाए, तो breakout अमान्य है (नकली breakout)।")

# ----------------------------- chart patterns: reversal ----------------------------- #
_item("CHART PATTERNS", "HEAD_SHOULDERS", "Head and Shoulders", "हेड एंड शोल्डर्स (सिर और कंधे) - पलटने वाला पैटर्न",
      "Head and shoulders: three peaks, the middle highest, after an uptrend; confirmed only below the neckline.",
      [("बनावट", "तेज़ी के बाद तीन शिखर: बीच वाला (सिर) सबसे ऊँचा और दोनों तरफ़ के (कंधे) लगभग बराबर। शिखरों के बीच की दो घाटियों को जोड़ने वाली रेखा 'नेकलाइन' कहलाती है।"),
       ("ट्रेंड का संदर्भ", "यह तेज़ी के ट्रेंड के बाद बनता है और ट्रेंड के कमज़ोर होने का संकेत माना जाता है। नेकलाइन टूटने से पहले यह सिर्फ़ संभावना है।"),
       ("अनुमानित लक्ष्य", "सिर से नेकलाइन तक की दूरी को नेकलाइन के टूटने के बिंदु से नीचे नापकर मोटा लक्ष्य निकाला जाता है। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "नेकलाइन टूटने से पहले बेचना जल्दबाज़ी है। टूटने के बाद भाव अक्सर नेकलाइन तक लौटकर उसे परखता है (retest)।")],
      ["पहले साफ़ तेज़ी का ट्रेंड था",
       "बीच का शिखर (सिर) सबसे ऊँचा है और दोनों कंधे लगभग बराबर हैं",
       "नेकलाइन खींची जा सकी",
       "दाएँ कंधे पर volume कम रहा",
       "कैंडल नेकलाइन के नीचे बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव सिर के ऊपर बंद हो जाए तो पैटर्न रद्द है। नेकलाइन टूटने के बाद भाव वापस नेकलाइन के ऊपर बंद हो जाए, तो breakdown नाकाम माना जाए।",
      aliases=("head and shoulders", "head shoulders", "h s"))

_item("CHART PATTERNS", "INV_HEAD_SHOULDERS", "Inverse Head and Shoulders", "इनवर्स हेड एंड शोल्डर्स (उल्टा सिर-कंधे) - पलटने वाला पैटर्न",
      "Inverse head and shoulders: three lows, the middle lowest, after a downtrend; confirmed only above the neckline.",
      [("बनावट", "मंदी के बाद तीन घाटियाँ: बीच वाली (सिर) सबसे नीची और दोनों तरफ़ की (कंधे) लगभग बराबर। इनके बीच के दो शिखरों को जोड़ने वाली रेखा नेकलाइन है।"),
       ("ट्रेंड का संदर्भ", "यह मंदी के ट्रेंड के बाद बनता है और ट्रेंड के बदलने की संभावना बताता है। नेकलाइन टूटने से पहले यह सिर्फ़ संभावना है।"),
       ("अनुमानित लक्ष्य", "सिर से नेकलाइन तक की दूरी को नेकलाइन के टूटने के बिंदु से ऊपर नापकर मोटा लक्ष्य निकाला जाता है। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "नेकलाइन के ऊपर बंद होने से पहले खरीदना जल्दबाज़ी है। टूटने के बाद retest आम है।")],
      ["पहले साफ़ मंदी का ट्रेंड था",
       "बीच की घाटी (सिर) सबसे नीची है और दोनों कंधे लगभग बराबर हैं",
       "नेकलाइन खींची जा सकी",
       "दाएँ कंधे पर बिकवाली का volume कम रहा",
       "कैंडल नेकलाइन के ऊपर बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव सिर के नीचे बंद हो जाए तो पैटर्न रद्द है। नेकलाइन के ऊपर निकलने के बाद भाव वापस नेकलाइन के नीचे बंद हो जाए, तो breakout नाकाम माना जाए।",
      aliases=("inverse head and shoulders", "inverse head shoulders", "inverted head and shoulders"))

_item("CHART PATTERNS", "DOUBLE_TOP", "Double Top", "डबल टॉप (दोहरा शिखर) - पलटने वाला पैटर्न",
      "Double top: two peaks at nearly the same level after an uptrend; confirmed only below the valley between them.",
      [("बनावट", "तेज़ी के बाद भाव लगभग एक ही ऊँचाई पर दो बार रुककर लौटता है, जिससे अंग्रेज़ी के 'M' जैसी आकृति बनती है। दोनों शिखरों के बीच की घाटी का निचला स्तर नेकलाइन है।"),
       ("ट्रेंड का संदर्भ", "यह तेज़ी के बाद बनता है और बताता है कि खरीदार दो बार वही स्तर पार नहीं कर पाए। यह तब तक पक्का नहीं है जब तक घाटी का स्तर न टूटे।"),
       ("अनुमानित लक्ष्य", "शिखर से घाटी तक की दूरी को घाटी के टूटने के बिंदु से नीचे नापकर मोटा लक्ष्य निकाला जाता है। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "दो बार रुकना कभी-कभी सिर्फ़ रेंज का हिस्सा होता है। घाटी टूटने से पहले बेचना जल्दबाज़ी है।")],
      ["पहले साफ़ तेज़ी का ट्रेंड था",
       "दो शिखर लगभग एक ही स्तर पर हैं",
       "दोनों के बीच घाटी (नेकलाइन) साफ़ है",
       "दूसरे शिखर पर volume पहले से कम या कमज़ोर रहा",
       "कैंडल घाटी के स्तर के नीचे बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव दोनों शिखरों के ऊपर बंद हो जाए, तो पैटर्न रद्द है। घाटी टूटने के बाद भाव वापस घाटी के ऊपर बंद हो जाए, तो breakdown नाकाम माना जाए।")

_item("CHART PATTERNS", "DOUBLE_BOTTOM", "Double Bottom", "डबल बॉटम (दोहरी घाटी) - पलटने वाला पैटर्न",
      "Double bottom: two lows at nearly the same level after a downtrend; confirmed only above the peak between them.",
      [("बनावट", "मंदी के बाद भाव लगभग एक ही नीचाई पर दो बार रुककर लौटता है, जिससे 'W' जैसी आकृति बनती है। दोनों घाटियों के बीच के शिखर का स्तर नेकलाइन है।"),
       ("ट्रेंड का संदर्भ", "यह मंदी के बाद बनता है और बताता है कि बेचने वाले दो बार वही स्तर नहीं तोड़ पाए। यह तब तक पक्का नहीं है जब तक बीच का शिखर पार न हो।"),
       ("अनुमानित लक्ष्य", "घाटी से शिखर तक की दूरी को शिखर पार होने के बिंदु से ऊपर नापकर मोटा लक्ष्य निकाला जाता है। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "दो बार रुकना कभी-कभी सिर्फ़ रेंज का हिस्सा होता है। शिखर पार होने से पहले खरीदना जल्दबाज़ी है।")],
      ["पहले साफ़ मंदी का ट्रेंड था",
       "दो घाटियाँ लगभग एक ही स्तर पर हैं",
       "दोनों के बीच का शिखर (नेकलाइन) साफ़ है",
       "दूसरी घाटी पर बिकवाली का volume कमज़ोर रहा",
       "कैंडल बीच के शिखर के ऊपर बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव दोनों घाटियों के नीचे बंद हो जाए, तो पैटर्न रद्द है। शिखर पार होने के बाद भाव वापस उसके नीचे बंद हो जाए, तो breakout नाकाम माना जाए।")

_item("CHART PATTERNS", "RISING_WEDGE", "Rising Wedge", "राइज़िंग वेज (चढ़ता फन्नी) - आम तौर पर कमज़ोरी का संकेत",
      "Rising wedge: both lines slope up and converge while the rises slow down; usually read as bearish.",
      [("बनावट", "दोनों रेखाएँ ऊपर की ओर झुकी हैं और आपस में सिकुड़ रही हैं। भाव नए ऊँचे भाव बना रहा है, पर हर बार चढ़ाई धीमी होती जाती है।"),
       ("ट्रेंड का संदर्भ", "तेज़ी के बाद बनने पर यह थकान का संकेत माना जाता है। मंदी के ट्रेंड के बीच बने तो यह सिर्फ़ एक उछाल हो सकता है। आम तौर पर निचली रेखा के टूटने पर कमज़ोरी की दिशा मानी जाती है।"),
       ("अनुमानित लक्ष्य", "कई लोग वेज के शुरू के स्तर तक वापसी को मोटा लक्ष्य मानते हैं। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "वेज के अंदर भाव ऊपर जा रहा होता है, इसलिए पहले से बेचना जल्दबाज़ी है। निचली रेखा के नीचे कैंडल बंद होने का इंतज़ार करें।")],
      ["दोनों रेखाएँ ऊपर झुकी हैं और सिकुड़ रही हैं",
       "हर चढ़ाई पिछली से धीमी या छोटी है",
       "वेज के दौरान volume घटा",
       "कैंडल निचली रेखा के नीचे बंद हुई और volume बढ़ा",
       "बड़े समय-सीमा का संदर्भ देखा गया",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव ऊपरी रेखा के ऊपर बंद हो जाए, या निचली रेखा टूटने के बाद भाव वापस वेज के अंदर बंद हो जाए, तो पैटर्न अमान्य है।")

_item("CHART PATTERNS", "FALLING_WEDGE", "Falling Wedge", "फ़ॉलिंग वेज (उतरता फन्नी) - आम तौर पर मज़बूती का संकेत",
      "Falling wedge: both lines slope down and converge while the falls slow down; usually read as bullish.",
      [("बनावट", "दोनों रेखाएँ नीचे की ओर झुकी हैं और आपस में सिकुड़ रही हैं। भाव नए नीचे भाव बना रहा है, पर हर बार गिरावट धीमी होती जाती है।"),
       ("ट्रेंड का संदर्भ", "मंदी के बाद बनने पर यह बिकवाली की थकान का संकेत माना जाता है। तेज़ी के ट्रेंड के बीच बने तो यह सिर्फ़ एक सुधार हो सकता है। आम तौर पर ऊपरी रेखा के टूटने पर मज़बूती की दिशा मानी जाती है।"),
       ("अनुमानित लक्ष्य", "कई लोग वेज के शुरू के स्तर तक वापसी को मोटा लक्ष्य मानते हैं। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "वेज के अंदर भाव नीचे जा रहा होता है, इसलिए पहले से खरीदना जल्दबाज़ी है। ऊपरी रेखा के ऊपर कैंडल बंद होने का इंतज़ार करें।")],
      ["दोनों रेखाएँ नीचे झुकी हैं और सिकुड़ रही हैं",
       "हर गिरावट पिछली से धीमी या छोटी है",
       "वेज के दौरान बिकवाली का volume घटा",
       "कैंडल ऊपरी रेखा के ऊपर बंद हुई और volume बढ़ा",
       "बड़े समय-सीमा का संदर्भ देखा गया",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव निचली रेखा के नीचे बंद हो जाए, या ऊपरी रेखा पार होने के बाद भाव वापस वेज के अंदर बंद हो जाए, तो पैटर्न अमान्य है।")

# ----------------------------- chart patterns: bilateral ----------------------------- #
_item("CHART PATTERNS", "SYM_TRIANGLE", "Symmetrical Triangle", "सिमेट्रिकल ट्रायंगल (बराबर तिकोना) - दोनों दिशा संभव",
      "Symmetrical triangle: lower highs and higher lows squeeze together; the direction is not known in advance.",
      [("बनावट", "ऊपर की रेखा नीचे उतरती है और नीचे की रेखा ऊपर उठती है, यानी highs नीचे और lows ऊपर होते जाते हैं। दोनों रेखाएँ एक बिंदु (शीर्ष) की ओर मिलती हैं।"),
       ("ट्रेंड का संदर्भ", "यह दोनों दिशा का पैटर्न है। अक्सर भाव पुराने ट्रेंड की दिशा में टूटता है, पर यह पक्का नहीं है। टूटने से पहले कोई ट्रेड नहीं।"),
       ("कब टूटना बेहतर", "शीर्ष (दोनों रेखाओं के मिलने के बिंदु) से बहुत पहले का breakout ज़्यादा भरोसेमंद माना जाता है। शीर्ष के बहुत पास का breakout कमज़ोर हो सकता है।"),
       ("सावधानी", "दोनों तरफ़ के नकली breakout आम हैं। कैंडल का बंद होना और volume देखें।")],
      ["highs नीचे और lows ऊपर होते जा रहे हैं",
       "दोनों रेखाओं पर कम से कम दो-दो छुअन हैं",
       "पैटर्न के दौरान volume घटता गया",
       "कैंडल किसी एक रेखा के बाहर बंद हुई (सिर्फ़ wick नहीं)",
       "breakout पर volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "breakout के बाद भाव वापस तिकोने के अंदर बंद हो जाए, तो breakout अमान्य है। टूटने से पहले कोई भी दिशा मान लेना ग़लत है।",
      aliases=("symmetrical triangle", "symmetric triangle", "triangle"))

# ----------------------------- candlestick patterns ----------------------------- #
_item("CANDLESTICKS", "HAMMER", "Hammer", "हैमर (हथौड़ा)",
      "Hammer: small body on top, long lower wick; matters only after a fall and near support.",
      [("आकार की पहचान", "छोटी body कैंडल के ऊपरी हिस्से में, नीचे की wick body से कम से कम दोगुनी लंबी, और ऊपर की wick बहुत छोटी या बिल्कुल नहीं। रंग (हरा या लाल) उतना ज़रूरी नहीं।"),
       ("Support/Resistance के पास संदर्भ", "यह गिरावट के बाद और support के पास बने तभी मायने रखता है। इसका मतलब है कि भाव नीचे गया पर खरीदारों ने उसे वापस ऊपर खींच लिया।"),
       ("पुष्टि", "अगली कैंडल हैमर के high के ऊपर बंद हो, तब संकेत मज़बूत माना जाता है। अकेले हैमर पर जल्दबाज़ी न करें।"),
       ("ग़लत संकेत से सावधानी", "रेंज के बीच में बना हैमर या तेज़ी के ट्रेंड के ऊपर बना ऐसा आकार (इसे अलग नाम से जानते हैं) वही मतलब नहीं रखता। बहुत छोटी कैंडल का हैमर भरोसे लायक़ नहीं।")],
      ["इससे पहले साफ़ गिरावट थी",
       "कैंडल support के पास या किसी अहम स्तर पर बनी",
       "नीचे की wick body से कम से कम दोगुनी लंबी है",
       "ऊपर की wick बहुत छोटी या नहीं है",
       "अगली कैंडल हैमर के high के ऊपर बंद हुई",
       "स्टॉप-लॉस हैमर के low के नीचे तय है और नुकसान 1% के अंदर है"],
      "भाव हैमर के low के नीचे बंद हो जाए, तो संकेत अमान्य है।")

_item("CANDLESTICKS", "SHOOTING_STAR", "Shooting Star", "शूटिंग स्टार (टूटता तारा)",
      "Shooting star: small body at the bottom, long upper wick; matters only after a rise and near resistance.",
      [("आकार की पहचान", "छोटी body कैंडल के निचले हिस्से में, ऊपर की wick body से कम से कम दोगुनी लंबी, और नीचे की wick बहुत छोटी या बिल्कुल नहीं।"),
       ("Support/Resistance के पास संदर्भ", "यह चढ़ाई के बाद और resistance के पास बने तभी मायने रखता है। इसका मतलब है कि भाव ऊपर गया पर बेचने वालों ने उसे वापस नीचे धकेल दिया।"),
       ("पुष्टि", "अगली कैंडल शूटिंग स्टार के low के नीचे बंद हो, तब संकेत मज़बूत माना जाता है।"),
       ("ग़लत संकेत से सावधानी", "रेंज के बीच में या मंदी के ट्रेंड के नीचे बना ऐसा आकार वही मतलब नहीं रखता। अकेली कैंडल पर ट्रेड न लें।")],
      ["इससे पहले साफ़ चढ़ाई थी",
       "कैंडल resistance के पास या किसी अहम स्तर पर बनी",
       "ऊपर की wick body से कम से कम दोगुनी लंबी है",
       "नीचे की wick बहुत छोटी या नहीं है",
       "अगली कैंडल शूटिंग स्टार के low के नीचे बंद हुई",
       "स्टॉप-लॉस शूटिंग स्टार के high के ऊपर तय है और नुकसान 1% के अंदर है"],
      "भाव शूटिंग स्टार के high के ऊपर बंद हो जाए, तो संकेत अमान्य है।")

_item("CANDLESTICKS", "BULL_ENGULFING", "Bullish Engulfing", "बुलिश एंगल्फ़िंग (तेज़ी की निगलने वाली कैंडल)",
      "Bullish engulfing: a green body that covers the whole body of the red candle before it, after a fall.",
      [("आकार की पहचान", "पहली कैंडल लाल (गिरावट की) और दूसरी हरी, जिसकी body पहली कैंडल की पूरी body को ढक ले (नीचे से शुरू होकर उसके ऊपर बंद हो)।"),
       ("Support/Resistance के पास संदर्भ", "गिरावट के बाद और support के पास बने तो खरीदारों की वापसी का संकेत माना जाता है। हरी कैंडल जितनी बड़ी और volume जितना ज़्यादा, संकेत उतना मज़बूत।"),
       ("पुष्टि", "अगली कैंडल का भाव एंगल्फ़िंग कैंडल के ऊपर टिके, तब भरोसा बढ़ता है।"),
       ("ग़लत संकेत से सावधानी", "बग़ल की (sideways) चाल में या बहुत छोटी पहली कैंडल पर बना एंगल्फ़िंग कमज़ोर होता है। resistance के ठीक नीचे बने तो आगे जगह कम होती है।")],
      ["इससे पहले साफ़ गिरावट थी",
       "कैंडल support के पास या किसी अहम स्तर पर बनी",
       "हरी body लाल body को पूरा ढकती है",
       "हरी कैंडल पर volume बढ़ा",
       "अगली कैंडल एंगल्फ़िंग कैंडल के ऊपर टिकी",
       "स्टॉप-लॉस एंगल्फ़िंग कैंडल के low के नीचे तय है और नुकसान 1% के अंदर है"],
      "भाव एंगल्फ़िंग कैंडल के low के नीचे बंद हो जाए, तो संकेत अमान्य है।")

_item("CANDLESTICKS", "BEAR_ENGULFING", "Bearish Engulfing", "बेयरिश एंगल्फ़िंग (मंदी की निगलने वाली कैंडल)",
      "Bearish engulfing: a red body that covers the whole body of the green candle before it, after a rise.",
      [("आकार की पहचान", "पहली कैंडल हरी (चढ़ाई की) और दूसरी लाल, जिसकी body पहली कैंडल की पूरी body को ढक ले (ऊपर से शुरू होकर उसके नीचे बंद हो)।"),
       ("Support/Resistance के पास संदर्भ", "चढ़ाई के बाद और resistance के पास बने तो बेचने वालों की वापसी का संकेत माना जाता है। लाल कैंडल जितनी बड़ी और volume जितना ज़्यादा, संकेत उतना मज़बूत।"),
       ("पुष्टि", "अगली कैंडल का भाव एंगल्फ़िंग कैंडल के नीचे टिके, तब भरोसा बढ़ता है।"),
       ("ग़लत संकेत से सावधानी", "बग़ल की चाल में या बहुत छोटी पहली कैंडल पर बना एंगल्फ़िंग कमज़ोर होता है। support के ठीक ऊपर बने तो आगे जगह कम होती है।")],
      ["इससे पहले साफ़ चढ़ाई थी",
       "कैंडल resistance के पास या किसी अहम स्तर पर बनी",
       "लाल body हरी body को पूरा ढकती है",
       "लाल कैंडल पर volume बढ़ा",
       "अगली कैंडल एंगल्फ़िंग कैंडल के नीचे टिकी",
       "स्टॉप-लॉस एंगल्फ़िंग कैंडल के high के ऊपर तय है और नुकसान 1% के अंदर है"],
      "भाव एंगल्फ़िंग कैंडल के high के ऊपर बंद हो जाए, तो संकेत अमान्य है।")

_item("CANDLESTICKS", "DOJI", "Doji", "डोजी (असमंजस की कैंडल)",
      "Doji: open and close almost equal; it shows doubt and is no signal by itself.",
      [("आकार की पहचान", "खुलने और बंद होने का भाव लगभग बराबर, यानी body लगभग नहीं के बराबर। ऊपर-नीचे की wick छोटी या लंबी हो सकती हैं।"),
       ("Support/Resistance के पास संदर्भ", "यह बताता है कि खरीदार और बेचने वाले असमंजस में हैं। लंबे ट्रेंड के बाद किसी अहम स्तर पर यह ठहराव या बदलाव की चेतावनी हो सकता है, पर अकेला यह कोई दिशा नहीं देता।"),
       ("पुष्टि", "अगली कैंडल जिस दिशा में साफ़ बंद हो, उसी को संकेत मानें। उससे पहले इंतज़ार करें।"),
       ("ग़लत संकेत से सावधानी", "ट्रेंड के बीच या बग़ल की चाल में doji बहुत आम है और उसका कोई ख़ास मतलब नहीं। उस पर ट्रेड न लें।")],
      ["doji एक अहम स्तर या लंबे ट्रेंड के बाद बनी है",
       "doji को अकेला संकेत नहीं माना गया",
       "अगली कैंडल की दिशा का इंतज़ार किया गया",
       "अगली कैंडल साफ़ बंद हुई और volume ने साथ दिया",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "अगली कैंडल उस दिशा के उलट बंद हो जिसकी आपने उम्मीद की थी, तो अनुमान अमान्य है। बिना पुष्टि के कोई ट्रेड नहीं।")

_item("CANDLESTICKS", "MORNING_STAR", "Morning Star", "मॉर्निंग स्टार (सुबह का तारा) - तीन कैंडल",
      "Morning star: long red, small star candle, long green closing well into the red; after a fall.",
      [("आकार की पहचान", "तीन कैंडल: (1) गिरावट की लंबी लाल कैंडल, (2) छोटी body वाली 'तारा' कैंडल जो नीचे रुकी हो, (3) लंबी हरी कैंडल जो पहली कैंडल की body के आधे से ऊपर बंद हो।"),
       ("Support/Resistance के पास संदर्भ", "गिरावट के बाद और support के पास बने तो बिकवाली की थकान और खरीदारों की वापसी का संकेत माना जाता है।"),
       ("पुष्टि", "तीसरी कैंडल के बाद भाव उसके ऊपर टिके, तब भरोसा बढ़ता है।"),
       ("ग़लत संकेत से सावधानी", "बग़ल की चाल में या बहुत छोटी कैंडलों पर बना यह पैटर्न कमज़ोर है। तीसरी कैंडल आधे से नीचे बंद हो तो इसे मॉर्निंग स्टार न मानें।")],
      ["इससे पहले साफ़ गिरावट थी",
       "पहली कैंडल लंबी और लाल है",
       "बीच की कैंडल छोटी body वाली (तारा) है",
       "तीसरी हरी कैंडल पहली कैंडल की body के आधे से ऊपर बंद हुई",
       "पैटर्न support के पास बना और volume ने साथ दिया",
       "स्टॉप-लॉस तारा कैंडल के low के नीचे तय है और नुकसान 1% के अंदर है"],
      "भाव तारा कैंडल (बीच वाली) के low के नीचे बंद हो जाए, तो पैटर्न अमान्य है।")

_item("CANDLESTICKS", "EVENING_STAR", "Evening Star", "ईवनिंग स्टार (शाम का तारा) - तीन कैंडल",
      "Evening star: long green, small star candle, long red closing well into the green; after a rise.",
      [("आकार की पहचान", "तीन कैंडल: (1) चढ़ाई की लंबी हरी कैंडल, (2) छोटी body वाली 'तारा' कैंडल जो ऊपर रुकी हो, (3) लंबी लाल कैंडल जो पहली कैंडल की body के आधे से नीचे बंद हो।"),
       ("Support/Resistance के पास संदर्भ", "चढ़ाई के बाद और resistance के पास बने तो खरीदारी की थकान और बेचने वालों की वापसी का संकेत माना जाता है।"),
       ("पुष्टि", "तीसरी कैंडल के बाद भाव उसके नीचे टिके, तब भरोसा बढ़ता है।"),
       ("ग़लत संकेत से सावधानी", "बग़ल की चाल में या बहुत छोटी कैंडलों पर बना यह पैटर्न कमज़ोर है। तीसरी कैंडल आधे से ऊपर बंद हो तो इसे ईवनिंग स्टार न मानें।")],
      ["इससे पहले साफ़ चढ़ाई थी",
       "पहली कैंडल लंबी और हरी है",
       "बीच की कैंडल छोटी body वाली (तारा) है",
       "तीसरी लाल कैंडल पहली कैंडल की body के आधे से नीचे बंद हुई",
       "पैटर्न resistance के पास बना और volume ने साथ दिया",
       "स्टॉप-लॉस तारा कैंडल के high के ऊपर तय है और नुकसान 1% के अंदर है"],
      "भाव तारा कैंडल (बीच वाली) के high के ऊपर बंद हो जाए, तो पैटर्न अमान्य है।")

# ----------------------------- the books: main ideas in our own words ----------------------------- #
_BOOK_INV = "इस सोच की सीमा (कब भरोसा न करें)"

_item("BOOKS", "BOOK_MURPHY", "Technical Analysis of the Financial Markets (Murphy)",
      "तकनीकी विश्लेषण की बुनियाद (किताब: Technical Analysis of the Financial Markets)",
      "Murphy: price moves in trends, volume should confirm, trends last until a clear reversal; indicators only confirm.",
      [("मुख्य सिद्धांत", "भाव ख़ुद सारी जानकारी दिखाता है। भाव ट्रेंड में चलता है, और ट्रेंड तब तक चलता रहता है जब तक पलटने के साफ़ संकेत न मिलें। volume को चाल की पुष्टि करनी चाहिए।"),
       ("Support और Resistance", "पुराने शिखर और घाटियाँ भविष्य में रुकावट या सहारा बनते हैं। टूटा हुआ resistance अक्सर support बन जाता है और उल्टा भी।"),
       ("कई समय-सीमाएँ", "बड़ी समय-सीमा का ट्रेंड पहले देखें, फिर छोटी समय-सीमा पर प्रवेश खोजें।"),
       ("इंडिकेटर", "इंडिकेटर भाव के पुराने आँकड़ों से बनते हैं, इसलिए वे पुष्टि के औज़ार हैं, भविष्यवाणी के नहीं।")],
      ["पहले बड़ी समय-सीमा का ट्रेंड देखा",
       "अहम support और resistance के क्षेत्र चिह्नित किए",
       "चाल के साथ volume की पुष्टि देखी",
       "इंडिकेटर को सिर्फ़ पुष्टि के लिए इस्तेमाल किया",
       "ट्रेंड पलटने की साफ़ शर्त पहले से लिखी"],
      "ट्रेंड हमेशा नहीं चलता। बग़ल की (sideways) चाल में ट्रेंड वाले नियम बार-बार ग़लत संकेत देते हैं, इसलिए तब WAIT करें।",
      _BOOK_INV)

_item("BOOKS", "BOOK_BULKOWSKI", "Encyclopedia of Chart Patterns (Bulkowski)",
      "चार्ट पैटर्न का विश्वकोश (किताब: Encyclopedia of Chart Patterns)",
      "Bulkowski: patterns are tendencies that also fail; wait for the breakout close, expect pullbacks, always use a stop.",
      [("मुख्य सिद्धांत", "हर चार्ट पैटर्न एक प्रवृत्ति है, गारंटी नहीं। हर पैटर्न कभी न कभी असफल होता है, इसलिए स्टॉप-लॉस हमेशा ज़रूरी है।"),
       ("breakout की जाँच", "भाव पैटर्न की रेखा के बाहर बंद हो, volume साथ दे, और बड़े ट्रेंड की दिशा में हो, तब भरोसा बढ़ता है। सिर्फ़ wick का बाहर निकलना काफ़ी नहीं।"),
       ("वापसी (pullback/throwback)", "breakout के बाद भाव अक्सर टूटे हुए स्तर तक लौटकर उसे परखता है। यह सामान्य है, पर स्तर टिकना चाहिए।"),
       ("अपना रिकॉर्ड", "अपने देखे हर पैटर्न का नतीजा जर्नल में लिखें। कुछ ट्रेडों से कोई नियम साबित नहीं होता।")],
      ["पैटर्न की सभी शर्तें चार्ट पर मिलीं, अंदाज़े से नहीं",
       "breakout की कैंडल बंद हुई (सिर्फ़ wick नहीं)",
       "volume और बड़े ट्रेंड की दिशा देखी",
       "असफल होने की शर्त (Invalidation) पहले लिखी",
       "नतीजा जर्नल में लिखने के लिए तैयार हूँ"],
      "बहुत कम ट्रेडों के नतीजे से किसी पैटर्न को 'पक्का' मान लेना ग़लत है। पैटर्न की गुणवत्ता और बाज़ार की स्थिति बदलती रहती है।",
      _BOOK_INV)

_item("BOOKS", "BOOK_NISON", "Japanese Candlestick Charting Techniques (Nison)",
      "जापानी कैंडलस्टिक चार्टिंग (किताब: Japanese Candlestick Charting Techniques)",
      "Nison: a candle shows who controlled the session; a pattern needs trend context and confirmation.",
      [("मुख्य सिद्धांत", "हर कैंडल दिखाती है कि उस समय खरीदारों या बेचने वालों में किसका हाथ ऊपर रहा। body और wick से यह ताक़त और अस्वीकृति (rejection) दिखती है।"),
       ("संदर्भ पहले", "कैंडल पैटर्न तभी काम का है जब वह सही जगह पर बने: चलते ट्रेंड के बाद और support या resistance के पास। बिना संदर्भ का पैटर्न शोर है।"),
       ("पुष्टि", "बहुत से पैटर्न अगली कैंडल की पुष्टि माँगते हैं। पुष्टि का इंतज़ार करने से कुछ मौक़े छूटते हैं, पर ग़लत संकेतों से बचाव होता है।"),
       ("मेल", "कैंडल के संकेत को चार्ट-पैटर्न, support/resistance और volume के साथ मिलाकर देखें।")],
      ["कैंडल सही जगह (अहम स्तर के पास) बनी",
       "पहले का ट्रेंड पैटर्न के अनुकूल है",
       "अगली कैंडल से पुष्टि की प्रतीक्षा की",
       "volume या दूसरे संकेत से मेल देखा",
       "पैटर्न रद्द होने का स्तर लिखा"],
      "बहुत छोटी समय-सीमा पर और कम volume में कैंडल पैटर्न बहुत शोर वाले होते हैं। बग़ल की चाल में इनके ग़लत संकेत ज़्यादा आते हैं।",
      _BOOK_INV)

_item("BOOKS", "BOOK_CANDLE_COURSE", "The Candlestick Course (Nison)",
      "कैंडलस्टिक कोर्स (किताब: The Candlestick Course)",
      "Candlestick Course: practical use of candles with reward-to-risk and western tools; patterns are a tool, not a system.",
      [("मुख्य सिद्धांत", "कैंडल पैटर्न को एक औज़ार की तरह सीखें, पूरी रणनीति की तरह नहीं। पहले पैटर्न पहचानना सीखें, फिर संदर्भ और पुष्टि जोड़ें।"),
       ("रिवॉर्ड बनाम रिस्क", "हर पैटर्न पर ट्रेड सोचने से पहले देखें कि स्टॉप कहाँ होगा और लक्ष्य तक जगह है या नहीं। कम से कम 2R का लक्ष्य न मिले तो छोड़ दें।"),
       ("पश्चिमी औज़ारों के साथ", "ट्रेंड-रेखा, support/resistance, moving average और volume के साथ कैंडल पैटर्न का मेल संकेत को मज़बूत बनाता है।"),
       ("अभ्यास", "चार्ट पर पुराने उदाहरण ढूँढकर पैटर्न पहचानने का अभ्यास करें, फिर जर्नल में अपने नतीजे लिखें।")],
      ["पैटर्न का नाम और उसकी शर्तें मुझे याद हैं",
       "स्टॉप-लॉस और लक्ष्य पहले तय किए",
       "रिवॉर्ड कम से कम 2R है",
       "पैटर्न का मेल support/resistance या ट्रेंड से देखा",
       "अभ्यास और नतीजा जर्नल में लिखा"],
      "सिर्फ़ कैंडल पैटर्न के भरोसे ट्रेड करना ठीक नहीं। रिवॉर्ड 2R से कम हो या स्टॉप बहुत दूर हो, तो ट्रेड छोड़ना बेहतर है।",
      _BOOK_INV)

_item("BOOKS", "BOOK_DOUGLAS", "Trading in the Zone (Douglas)",
      "ट्रेडिंग का मानसिक पक्ष (किताब: Trading in the Zone)",
      "Douglas: think in probabilities, accept the risk before the trade, follow your rules over many trades.",
      [("मुख्य सिद्धांत", "हर ट्रेड का नतीजा अनिश्चित है। कोई सेटअप बस थोड़ी बेहतर संभावना देता है, और उसका फ़ायदा बहुत से ट्रेडों के बाद दिखता है, किसी एक ट्रेड में नहीं।"),
       ("पहले जोखिम स्वीकारें", "ट्रेड लेने से पहले मान लें कि यह घाटे में जा सकता है, और उतना ही नुकसान तय करें जो आप चैन से सह सकें।"),
       ("नियम का पालन", "नियम पहले से लिखें और उन्हें हर बार एक जैसे निभाएँ। एक जीत या एक हार से अपना तरीका न बदलें।"),
       ("भावनाएँ", "डर, लालच और अति-आत्मविश्वास ग़लत फ़ैसले कराते हैं। जल्दी या बदला लेने के लिए ट्रेड न करें।")],
      ["मैंने मान लिया है कि यह ट्रेड घाटे में जा सकता है",
       "नुकसान की सीमा (स्टॉप-लॉस) पहले तय है",
       "मैं नियम के अनुसार ट्रेड कर रहा हूँ, मन के अनुसार नहीं",
       "मैं डर, लालच या बदला लेने की भावना में नहीं हूँ",
       "मैं नतीजे को कई ट्रेडों की श्रृंखला के रूप में देख रहा हूँ"],
      "यह सोच अनुशासन का तरीक़ा है, मुनाफ़े की गारंटी नहीं। थके, ग़ुस्से या जल्दबाज़ी में हों तो ट्रेड न करें।",
      _BOOK_INV)

_item("BOOKS", "BOOK_ELDER", "Trading for a Living (Elder)",
      "ट्रेडिंग को पेशे की तरह लेना (किताब: Trading for a Living)",
      "Elder: mind, method and money; small fixed risk per trade, a monthly loss cap, a diary and a three-screen view.",
      [("तीन बातें", "मन (अपनी भावनाएँ), तरीक़ा (साफ़ लिखे नियम) और पैसा (जोखिम का प्रबंधन)। तीनों साथ चलें तभी टिके रहना संभव है।"),
       ("छोटा तय जोखिम", "हर ट्रेड में पूँजी का बहुत छोटा, तय हिस्सा ही जोखिम में डालें और महीने की नुकसान-सीमा भी तय रखें। हमारे ऐप में यह और सख़्त है: एक ट्रेड में अधिकतम 1% और एक दिन में 2% नुकसान पर लॉक।"),
       ("तीन-स्क्रीन सोच", "बड़ी समय-सीमा से ट्रेंड, बीच की से सेटअप, और छोटी से प्रवेश का समय देखें। बड़ी और छोटी की दिशा टकराए तो इंतज़ार करें।"),
       ("ट्रेडिंग डायरी", "हर ट्रेड का कारण, नतीजा और सीख लिखें। अपनी डायरी देखकर ही अपनी आदतें सुधरती हैं।")],
      ["मेरा जोखिम एक ट्रेड में 1% से ऊपर नहीं है",
       "आज और इस महीने की नुकसान-सीमा मुझे पता है",
       "बड़ी, बीच की और छोटी समय-सीमा की दिशा देखी",
       "ट्रेड का कारण और नतीजा डायरी में लिखूँगा",
       "मैं भावनाओं की जगह लिखे नियमों से चल रहा हूँ"],
      "नियम सिर्फ़ तब काम करते हैं जब आप उन्हें निभाते हैं। लगातार ग़लतियाँ या दिन की नुकसान-सीमा आए तो अभ्यास रोककर समीक्षा करें।",
      _BOOK_INV)

# ----------------------------- risk, money management, psychology ----------------------------- #
_RISK_INV = "कब यह नियम टूटा माना जाएगा"

_item("RISK AND PSYCHOLOGY", "RISK_PROBABILITY", "Probability thinking", "संभावना की सोच (हर ट्रेड का नतीजा अनिश्चित)",
      "Every trade result is uncertain; a setup only gives a better chance, not a promise.",
      [("मुख्य बात", "कोई भी पैटर्न, इंडिकेटर, ट्रेडर या AI हर बार सही नहीं होता। हम सिर्फ़ यह देखते हैं कि कोई सेटअप बेहतर संभावना देता है, और नुकसान छोटा रखते हैं।"),
       ("इसका मतलब", "एक हार का मतलब ग़लत तरीक़ा नहीं, और एक जीत का मतलब सही तरीक़ा नहीं। कई ट्रेडों का रिकॉर्ड देखकर ही कुछ कहा जा सकता है।"),
       ("व्यवहार में", "अपनी योजना में लिखें कि कब सेटअप अमान्य होगा। अनिश्चित हालत में WAIT एक वैध फ़ैसला है।")],
      ["मैं इस ट्रेड को निश्चित नहीं मान रहा",
       "सेटअप अमान्य होने की शर्त पहले से लिखी है",
       "मैं 'पक्का मुनाफ़ा' या 'गारंटी' जैसी सोच से दूर हूँ",
       "साफ़ न दिखे तो WAIT करने को तैयार हूँ"],
      "कोई ऐसा दावा सुनें जिसमें 'पक्का मुनाफ़ा', 'sure-shot' या 'बिना जोखिम' कहा जाए, तो उस पर भरोसा न करें।", _RISK_INV)

_item("RISK AND PSYCHOLOGY", "RISK_ONE_PERCENT", "1 percent rule", "1% अधिकतम जोखिम नियम",
      "Risk at most 1 percent of capital on one trade; the app also locks after a 2 percent loss in a day.",
      [("नियम", "एक ट्रेड में स्टॉप-लॉस लगने पर नुकसान पूँजी के 1% से अधिक नहीं होना चाहिए। हमारे ऐप में 2% दैनिक नुकसान पर लॉक भी लग जाता है।"),
       ("हिसाब", "मात्रा = (पूँजी x 1%) / (प्रवेश भाव - स्टॉप भाव)। उदाहरण: पूँजी 1,00,000, जोखिम 1,000, प्रवेश 100, स्टॉप 98, मात्रा = 1000 / 2 = 500।"),
       ("ध्यान दें", "फ़ीस, slippage और gap अलग से जोड़ें। स्टॉप पास खींचकर मात्रा बढ़ाना ग़लत है: पहले स्टॉप तय होता है, फिर मात्रा निकलती है।")],
      ["स्टॉप-लॉस पहले तय किया, फिर मात्रा निकाली",
       "स्टॉप पर कुल नुकसान पूँजी के 1% के अंदर है",
       "फ़ीस और slippage का असर सोचा",
       "आज का कुल नुकसान 2% की सीमा के अंदर है"],
      "स्टॉप-लॉस पर नुकसान 1% से ज़्यादा बैठे, या आज का नुकसान 2% तक पहुँच जाए, तो नया ट्रेड न लें।", _RISK_INV)

_item("RISK AND PSYCHOLOGY", "RISK_TWO_R", "2R reward rule", "कम से कम 2R रिवॉर्ड नियम",
      "Aim for at least twice the risk as possible reward; the target needs a reason in the chart.",
      [("नियम", "1R का मतलब आपका तय जोखिम है। संभावित लाभ कम से कम 2R हो, तभी ट्रेड पर विचार करें। जैसे जोखिम 500 हो तो लक्ष्य कम से कम 1,000 का हो।"),
       ("सीमा", "2R का लक्ष्य अपने आप मुनाफ़े वाली रणनीति नहीं बना देता। जीतने वाले ट्रेडों का प्रतिशत, फ़ीस और slippage भी मायने रखते हैं।"),
       ("लक्ष्य का आधार", "लक्ष्य चार्ट के अगले स्तर पर आधारित हो, सिर्फ़ बड़ा दिखाने के लिए दूर न रखा जाए।")],
      ["लक्ष्य चार्ट के किसी स्तर पर आधारित है",
       "संभावित लाभ कम से कम 2R है",
       "लक्ष्य तक का रास्ता किसी बड़े resistance/support से बंद नहीं है",
       "फ़ीस के बाद भी हिसाब ठीक बैठता है"],
      "रिवॉर्ड 2R से कम बैठे या लक्ष्य तक की जगह कम हो, तो ट्रेड छोड़ दें।", _RISK_INV)

_item("RISK AND PSYCHOLOGY", "RISK_STOP_SIZE", "Stop-loss and position size", "स्टॉप-लॉस और पोज़िशन साइज़िंग के सिद्धांत",
      "Stop where the idea is proven wrong, never closer than normal noise, never moved further; size follows the stop.",
      [("स्टॉप कहाँ", "वहाँ जहाँ आपका विचार ग़लत साबित होता है (किसी स्तर के उस पार), मनमर्ज़ी की रक़म पर नहीं। आम हलचल (लगभग 1.5 ATR) से पास न रखें।"),
       ("स्टॉप का अनुशासन", "स्टॉप को नुकसान की ओर कभी दूर न खिसकाएँ। फ़ायदे में आगे (trailing) खिसकाना ठीक है, अगर नियम पहले से लिखा हो।"),
       ("सीमा", "gap या तेज़ बाज़ार में स्टॉप अपने भाव पर भरेगा, इसकी गारंटी नहीं।"),
       ("मात्रा", "मात्रा स्टॉप की दूरी से तय होती है, भरोसे या भावना से नहीं।")],
      ["स्टॉप उस जगह है जहाँ विचार ग़लत साबित होता है",
       "स्टॉप आम हलचल से पास नहीं है",
       "मैं स्टॉप को दूर नहीं खिसकाऊँगा",
       "मात्रा स्टॉप की दूरी से निकाली है",
       "gap और slippage का जोखिम समझता हूँ"],
      "स्टॉप हटाना या नुकसान में उसे और दूर करना नियम का टूटना है। ऐसा होने पर ट्रेड बंद करें और जर्नल में ग़लती लिखें।", _RISK_INV)

_item("RISK AND PSYCHOLOGY", "RISK_EMOTIONS", "Fear, greed and hurry", "डर, लालच और जल्दबाज़ी से बचने के नियम",
      "Do not trade from fear, greed, hurry, FOMO or revenge; pause after two mistakes.",
      [("डर", "सही सेटअप पर भी हाथ काँपना, या जल्दी निकल जाना। इलाज: योजना पहले लिखें और छोटा, तय जोखिम रखें।"),
       ("लालच", "'थोड़ा और रुक जाऊँ' से मुनाफ़ा घाटे में बदलता है। इलाज: लक्ष्य और बाहर निकलने का नियम पहले से लिखें।"),
       ("जल्दबाज़ी और FOMO", "तेज़ चाल देखकर बिना सेटअप के कूद पड़ना। इलाज: चेकलिस्ट पूरी हुए बिना प्रवेश नहीं, और चाल के पीछे दौड़ना नहीं।"),
       ("बदला लेने की भावना", "घाटे के बाद तुरंत बड़ा दाँव। इलाज: लगातार दो ग़लतियों पर रुकें। हमारे ऐप में ऐसा होते ही अभ्यास लॉक हो जाता है।")],
      ["मैं शांत हूँ, थका या ग़ुस्से में नहीं",
       "मैं पिछला घाटा वापस पाने की जल्दी में नहीं हूँ",
       "मैं चाल के पीछे नहीं दौड़ रहा",
       "चेकलिस्ट पूरी हुई, तभी आगे बढ़ रहा हूँ",
       "आज के लिए ट्रेडों की अधिकतम संख्या तय है"],
      "ग़ुस्सा, डर, बदला या जल्दबाज़ी महसूस हो तो ट्रेड न लें। लगातार दो ग़लतियाँ हों तो रुकें, जर्नल लिखें और अगले दिन लौटें।", _RISK_INV)


# ----------------------------- more chart patterns (added in the second round) ----------------------------- #
_item("CHART PATTERNS", "CUP_HANDLE", "Cup and Handle", "कप एंड हैंडल (प्याला और मूठ) - जारी रहने वाला पैटर्न",
      "Cup and handle: a rounded U-shaped cup, then a small shallow pullback (the handle); a bullish continuation tendency.",
      [("बनावट", "पहले एक गोल, 'U' आकार का प्याला: भाव धीरे-धीरे गिरकर तल बनाता है और फिर धीरे-धीरे लौटकर लगभग बाएँ किनारे की ऊँचाई तक आता है। उसके बाद एक छोटा, उथला सा गिरावट वाला हिस्सा बनता है, जिसे हैंडल (मूठ) कहते हैं।"),
       ("ट्रेंड का संदर्भ", "यह आम तौर पर पहले की चढ़ाई के बाद आराम के रूप में बनता है और तेज़ी के जारी रहने की प्रवृत्ति दिखाता है। प्याला जितना गोल और साफ़ हो, बनावट उतनी भरोसेमंद मानी जाती है।"),
       ("breakout कहाँ", "हैंडल की ऊपरी रेखा (और प्याले के किनारे) के ऊपर कैंडल बंद हो और volume बढ़े, तब breakout माना जाता है।"),
       ("अनुमानित लक्ष्य", "कई लोग प्याले की गहराई को breakout बिंदु से ऊपर नापकर मोटा लक्ष्य निकालते हैं। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "'V' जैसा तेज़ गिरकर तेज़ उठने वाला आकार प्याला नहीं है। बहुत गहरा या बहुत लंबा हैंडल कमज़ोरी का संकेत हो सकता है।")],
      ["पहले चढ़ाई का ट्रेंड था",
       "प्याला गोल 'U' जैसा है, तेज़ 'V' नहीं",
       "दाएँ किनारे का भाव लगभग बाएँ किनारे तक लौटा",
       "हैंडल छोटा और उथला है, प्याले के ऊपरी हिस्से में बना",
       "कैंडल हैंडल की ऊपरी रेखा के ऊपर बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव हैंडल के low के नीचे बंद हो जाए, या हैंडल प्याले के आधे से ज़्यादा गहरा निकल जाए, या breakout के बाद भाव वापस प्याले के अंदर बंद हो जाए, तो पैटर्न अमान्य है।",
      aliases=("cup and handle", "cup handle", "cup with handle"))

_item("CHART PATTERNS", "ROUNDING_BOTTOM", "Rounding Bottom (Saucer)", "राउंडिंग बॉटम / सॉसर (तश्तरी) - पलटने वाला पैटर्न",
      "Rounding bottom (saucer): a slow, gradual turn from a fall into a rise; patience is needed and it can fail.",
      [("बनावट", "गिरावट धीरे-धीरे धीमी होती है, भाव एक गोल तल बनाता है और फिर धीरे-धीरे ऊपर लौटता है, जैसे तश्तरी या कटोरा। यह बनने में लंबा समय लेता है।"),
       ("ट्रेंड का संदर्भ", "यह मंदी के बाद बनता है और बिकवाली की धीमी थकान और खरीदारों के धीरे-धीरे लौटने का संकेत माना जाता है। volume अक्सर तल पर कम और दाईं ओर चढ़ाई में बढ़ता है।"),
       ("breakout कहाँ", "बाएँ किनारे के स्तर (जहाँ से गिरावट शुरू हुई थी) के ऊपर कैंडल बंद हो और volume बढ़े।"),
       ("सावधानी", "यह धीमा पैटर्न है और बीच में नकली उठान आम हैं। जल्दबाज़ी में तल पर खरीदने से बचें, बनावट पूरी होने का इंतज़ार करें।")],
      ["पहले साफ़ गिरावट का ट्रेंड था",
       "गिरावट धीरे-धीरे धीमी हुई और गोल तल बना",
       "दाईं ओर की चढ़ाई धीरे-धीरे और लगातार है",
       "तल पर volume कम और चढ़ाई में बढ़ता दिखा",
       "कैंडल बाएँ किनारे के स्तर के ऊपर बंद हुई",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव तश्तरी के तल (सबसे नीचे के low) के नीचे बंद हो जाए, या breakout के बाद वापस बाएँ किनारे के नीचे बंद हो जाए, तो पैटर्न अमान्य है।",
      aliases=("rounding bottom", "saucer", "saucer bottom", "bowl"))

_item("CHART PATTERNS", "ROUNDING_TOP", "Rounding Top", "राउंडिंग टॉप (गोल शिखर) - पलटने वाला पैटर्न",
      "Rounding top: a slow, gradual turn from a rise into a fall; it can fail and needs confirmation.",
      [("बनावट", "चढ़ाई धीरे-धीरे धीमी होती है, भाव एक गोल शिखर बनाता है और फिर धीरे-धीरे नीचे लौटता है, जैसे उल्टा कटोरा।"),
       ("ट्रेंड का संदर्भ", "यह चढ़ाई के बाद बनता है और खरीदारी की धीमी थकान और बेचने वालों के धीरे-धीरे हावी होने का संकेत माना जाता है।"),
       ("breakdown कहाँ", "शिखर बनने से पहले के support के स्तर (जहाँ से चढ़ाई शुरू हुई थी) के नीचे कैंडल बंद हो और volume बढ़े।"),
       ("सावधानी", "शिखर पर बेचना जल्दबाज़ी है। बनावट पूरी होने और स्तर टूटने का इंतज़ार करें।")],
      ["पहले साफ़ चढ़ाई का ट्रेंड था",
       "चढ़ाई धीरे-धीरे धीमी हुई और गोल शिखर बना",
       "दाईं ओर की गिरावट धीरे-धीरे और लगातार है",
       "शिखर के बाद volume घटता या बिकवाली का volume बढ़ता दिखा",
       "कैंडल शुरू के support-स्तर के नीचे बंद हुई",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव शिखर (सबसे ऊपर के high) के ऊपर बंद हो जाए, या breakdown के बाद वापस शुरू के स्तर के ऊपर बंद हो जाए, तो पैटर्न अमान्य है।",
      aliases=("rounding top", "inverted saucer"))

_item("CHART PATTERNS", "ASC_CHANNEL", "Ascending Channel", "एसेंडिंग चैनल (चढ़ता चैनल) - ट्रेंड का पैटर्न",
      "Ascending channel: two parallel rising lines holding the price; a trend-following structure, not a promise.",
      [("बनावट", "दो लगभग समानांतर रेखाएँ ऊपर की ओर झुकी हुई: नीचे की रेखा ऊँचे होते lows को जोड़ती है और ऊपर की रेखा ऊँचे होते highs को। भाव इन दोनों के बीच चलता है।"),
       ("ट्रेंड का संदर्भ", "यह तेज़ी के ट्रेंड की बनावट है। निचली रेखा के पास पुल-बैक पर खरीदारी के मौक़े और ऊपरी रेखा के पास मुनाफ़ा निकालने के विचार देखे जाते हैं।"),
       ("चैनल का टूटना", "निचली रेखा के नीचे बंद होना ट्रेंड के कमज़ोर होने का संकेत माना जाता है। ऊपरी रेखा के ऊपर बंद होना तेज़ी के तेज़ होने का संकेत हो सकता है, पर कई बार वापस भी लौटता है।"),
       ("सावधानी", "रेखाएँ अपनी सुविधा से न खींचें: हर रेखा पर कम से कम दो छुअन होनी चाहिए। चैनल के बीच में रिस्क-रिवॉर्ड ख़राब रहता है।")],
      ["दोनों रेखाएँ लगभग समानांतर और ऊपर झुकी हैं",
       "हर रेखा पर कम से कम दो छुअन हैं",
       "बड़ा ट्रेंड ऊपर की ओर है",
       "प्रवेश निचली रेखा के पास पुष्ट पुल-बैक पर सोचा, बीच में नहीं",
       "लक्ष्य तक कम से कम 2R की जगह है",
       "स्टॉप-लॉस निचली रेखा के नीचे तय है और नुकसान 1% के अंदर है"],
      "भाव निचली रेखा के नीचे बंद हो जाए, तो चढ़ते चैनल का विचार अमान्य है। रेखाएँ बार-बार बदलनी पड़ें तो चैनल है ही नहीं।",
      aliases=("ascending channel", "rising channel", "up channel", "price channel", "channel"))

_item("CHART PATTERNS", "DESC_CHANNEL", "Descending Channel", "डिसेंडिंग चैनल (उतरता चैनल) - ट्रेंड का पैटर्न",
      "Descending channel: two parallel falling lines holding the price; a trend-following structure, not a promise.",
      [("बनावट", "दो लगभग समानांतर रेखाएँ नीचे की ओर झुकी हुई: ऊपर की रेखा नीचे होते highs को जोड़ती है और नीचे की रेखा नीचे होते lows को। भाव इन दोनों के बीच चलता है।"),
       ("ट्रेंड का संदर्भ", "यह मंदी के ट्रेंड की बनावट है। ऊपरी रेखा के पास उछाल पर बिकवाली के मौक़े और निचली रेखा के पास मुनाफ़ा निकालने के विचार देखे जाते हैं।"),
       ("चैनल का टूटना", "ऊपरी रेखा के ऊपर बंद होना ट्रेंड के कमज़ोर होने का संकेत माना जाता है। निचली रेखा के नीचे बंद होना मंदी के तेज़ होने का संकेत हो सकता है, पर कई बार वापस भी लौटता है।"),
       ("सावधानी", "हर रेखा पर कम से कम दो छुअन होनी चाहिए। चैनल के बीच में रिस्क-रिवॉर्ड ख़राब रहता है।")],
      ["दोनों रेखाएँ लगभग समानांतर और नीचे झुकी हैं",
       "हर रेखा पर कम से कम दो छुअन हैं",
       "बड़ा ट्रेंड नीचे की ओर है",
       "प्रवेश ऊपरी रेखा के पास पुष्ट उछाल पर सोचा, बीच में नहीं",
       "लक्ष्य तक कम से कम 2R की जगह है",
       "स्टॉप-लॉस ऊपरी रेखा के ऊपर तय है और नुकसान 1% के अंदर है"],
      "भाव ऊपरी रेखा के ऊपर बंद हो जाए, तो उतरते चैनल का विचार अमान्य है। रेखाएँ बार-बार बदलनी पड़ें तो चैनल है ही नहीं।",
      aliases=("descending channel", "falling channel", "down channel"))

_item("CHART PATTERNS", "BROADENING", "Broadening / Megaphone", "ब्रॉडनिंग / मेगाफ़ोन (फैलता आकार) - अस्थिर, दोनों दिशा",
      "Broadening (megaphone): highs get higher and lows get lower, the swings grow; unstable, best avoided until it resolves.",
      [("बनावट", "ऊपर की रेखा ऊपर की ओर और नीचे की रेखा नीचे की ओर फैलती जाती है, यानी highs ऊँचे और lows नीचे होते जाते हैं। भाव के झटके हर बार बड़े होते हैं, मेगाफ़ोन की तरह।"),
       ("ट्रेंड का संदर्भ", "यह बढ़ती अस्थिरता और अनिश्चितता का संकेत है, और अक्सर बड़ी चाल के बाद या भावुक बाज़ार में दिखता है। इसकी दिशा पहले से तय नहीं होती।"),
       ("कैसे देखें", "इसके अंदर ट्रेड करना मुश्किल है क्योंकि स्टॉप बहुत चौड़े रखने पड़ते हैं और झटके बड़े होते हैं। सावधान रहना और WAIT करना अक्सर बेहतर है।"),
       ("पुष्टि", "किसी निर्णायक दिशा के लिए भाव का एक रेखा के बाहर बंद होकर टिकना और volume का साथ देखें। उससे पहले कोई अनुमान नहीं।")],
      ["highs ऊँचे और lows नीचे होते जा रहे हैं",
       "दोनों रेखाओं पर कम से कम दो-दो छुअन हैं",
       "झटके हर बार बड़े हो रहे हैं (अस्थिरता बढ़ रही है)",
       "स्टॉप इतना चौड़ा नहीं कि 1% की सीमा टूटे, वरना ट्रेड नहीं",
       "कैंडल किसी रेखा के बाहर बंद होकर टिकी और volume ने साथ दिया"],
      "breakout के बाद भाव वापस फैलते आकार के अंदर बंद हो जाए, तो संकेत अमान्य है। चौड़ा स्टॉप 1% की सीमा में न बैठे, तो ट्रेड न लें।",
      aliases=("broadening", "broadening formation", "megaphone", "expanding triangle"))

_item("CHART PATTERNS", "DIAMOND", "Diamond", "डायमंड (हीरा) - अक्सर पलटने वाला, दुर्लभ पैटर्न",
      "Diamond: first widening, then narrowing swings in a diamond shape; a rare tendency that often follows a strong move.",
      [("बनावट", "पहले झटके फैलते हैं (ब्रॉडनिंग जैसा) और फिर सिकुड़ते हैं (तिकोने जैसा), जिससे हीरे जैसी आकृति बनती है। यह बनावट काफ़ी दुर्लभ और पहचानने में कठिन है।"),
       ("ट्रेंड का संदर्भ", "यह अक्सर एक लंबी चाल के बाद ट्रेंड के बदलने की संभावना बताता है। तेज़ी के बाद नीचे का और मंदी के बाद ऊपर का टूटना आम माना जाता है, पर यह पक्का नहीं।"),
       ("breakout कहाँ", "आकृति के दाईं ओर की सिकुड़ती रेखाओं में से किसी एक के बाहर कैंडल बंद हो और volume बढ़े।"),
       ("सावधानी", "इसे ग़लत पहचानना आसान है। अगर दोनों आधे साफ़ न दिखें तो इसे हीरा न मानें और WAIT करें।")],
      ["पहले एक लंबी और साफ़ चाल थी",
       "पहले फैलते और फिर सिकुड़ते झटके साफ़ दिखते हैं",
       "सिकुड़ती रेखाओं पर कम से कम दो-दो छुअन हैं",
       "कैंडल सिकुड़ती रेखा के बाहर बंद हुई",
       "breakout पर volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "breakout के बाद भाव वापस हीरे के अंदर बंद हो जाए, तो पैटर्न अमान्य है। आकृति साफ़ न हो तो उसे हीरा मानना ही ग़लत है।",
      aliases=("diamond", "diamond top", "diamond bottom"))

_item("CHART PATTERNS", "TRIPLE_TOP", "Triple Top", "ट्रिपल टॉप (तिहरा शिखर) - पलटने वाला पैटर्न",
      "Triple top: three peaks at nearly the same level after an uptrend; confirmed only below the lowest valley.",
      [("बनावट", "चढ़ाई के बाद भाव लगभग एक ही ऊँचाई पर तीन बार रुककर लौटता है। दोनों घाटियों में से सबसे नीची घाटी का स्तर नेकलाइन (support) है।"),
       ("ट्रेंड का संदर्भ", "यह तेज़ी के बाद बनता है और बताता है कि खरीदार तीन बार वही स्तर पार नहीं कर पाए। यह तब तक पक्का नहीं है जब तक नेकलाइन न टूटे।"),
       ("अनुमानित लक्ष्य", "शिखर से नेकलाइन तक की दूरी को नेकलाइन टूटने के बिंदु से नीचे नापकर मोटा लक्ष्य निकाला जाता है। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "तीन बार रुकना कभी-कभी सिर्फ़ रेंज का हिस्सा होता है। नेकलाइन टूटने से पहले बेचना जल्दबाज़ी है।")],
      ["पहले साफ़ तेज़ी का ट्रेंड था",
       "तीन शिखर लगभग एक ही स्तर पर हैं",
       "नेकलाइन (सबसे नीची घाटी) साफ़ खींची जा सकी",
       "हर नए शिखर पर volume कमज़ोर होता गया",
       "कैंडल नेकलाइन के नीचे बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव तीनों शिखरों के ऊपर बंद हो जाए, तो पैटर्न रद्द है। नेकलाइन टूटने के बाद वापस उसके ऊपर बंद हो जाए, तो breakdown नाकाम माना जाए।")

_item("CHART PATTERNS", "TRIPLE_BOTTOM", "Triple Bottom", "ट्रिपल बॉटम (तिहरी घाटी) - पलटने वाला पैटर्न",
      "Triple bottom: three lows at nearly the same level after a downtrend; confirmed only above the highest peak between them.",
      [("बनावट", "मंदी के बाद भाव लगभग एक ही नीचाई पर तीन बार रुककर लौटता है। बीच के दोनों शिखरों में से सबसे ऊँचे शिखर का स्तर नेकलाइन (resistance) है।"),
       ("ट्रेंड का संदर्भ", "यह मंदी के बाद बनता है और बताता है कि बेचने वाले तीन बार वही स्तर नहीं तोड़ पाए। यह तब तक पक्का नहीं है जब तक नेकलाइन पार न हो।"),
       ("अनुमानित लक्ष्य", "घाटी से नेकलाइन तक की दूरी को नेकलाइन पार होने के बिंदु से ऊपर नापकर मोटा लक्ष्य निकाला जाता है। यह सिर्फ़ अंदाज़ा है।"),
       ("सावधानी", "तीन बार रुकना कभी-कभी सिर्फ़ रेंज का हिस्सा होता है। नेकलाइन पार होने से पहले खरीदना जल्दबाज़ी है।")],
      ["पहले साफ़ मंदी का ट्रेंड था",
       "तीन घाटियाँ लगभग एक ही स्तर पर हैं",
       "नेकलाइन (सबसे ऊँचा बीच का शिखर) साफ़ खींची जा सकी",
       "हर नई घाटी पर बिकवाली का volume कमज़ोर होता गया",
       "कैंडल नेकलाइन के ऊपर बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव तीनों घाटियों के नीचे बंद हो जाए, तो पैटर्न रद्द है। नेकलाइन पार होने के बाद वापस उसके नीचे बंद हो जाए, तो breakout नाकाम माना जाए।")

_item("CHART PATTERNS", "INV_CUP_HANDLE", "Inverted Cup and Handle", "उल्टा कप एंड हैंडल - जारी रहने/पलटने का पैटर्न (मंदी की ओर)",
      "Inverted cup and handle: a rounded dome, then a small shallow bounce; a bearish tendency, not a promise.",
      [("बनावट", "एक गोल गुंबद (उल्टा प्याला): भाव धीरे-धीरे चढ़कर शिखर बनाता है और धीरे-धीरे लौटकर लगभग बाएँ किनारे की ऊँचाई तक आता है। उसके बाद एक छोटी, उथली उछाल (हैंडल) बनती है।"),
       ("ट्रेंड का संदर्भ", "यह मंदी की ओर झुकाव वाली बनावट है, जो मंदी के जारी रहने या चढ़ाई के बाद कमज़ोरी के रूप में दिख सकती है।"),
       ("breakdown कहाँ", "हैंडल की निचली रेखा (और गुंबद के किनारे) के नीचे कैंडल बंद हो और volume बढ़े।"),
       ("सावधानी", "तेज़ 'उल्टा V' गुंबद नहीं है। बहुत गहरी हैंडल वाली उछाल कमज़ोरी की जगह मज़बूती भी हो सकती है।")],
      ["गुंबद गोल है, तेज़ 'उल्टा V' नहीं",
       "दाएँ किनारे का भाव लगभग बाएँ किनारे तक लौटा",
       "हैंडल छोटा और उथला है",
       "बड़ा ट्रेंड मंदी की ओर है या चढ़ाई थकी हुई दिखती है",
       "कैंडल हैंडल की निचली रेखा के नीचे बंद हुई और volume बढ़ा",
       "स्टॉप-लॉस की जगह तय है और नुकसान 1% के अंदर है"],
      "भाव हैंडल के high के ऊपर बंद हो जाए, या breakdown के बाद वापस गुंबद के अंदर बंद हो जाए, तो पैटर्न अमान्य है।",
      aliases=("inverted cup and handle", "inverse cup and handle", "inverted cup"))

_BOOK_ALIASES = {
    "BOOK_MURPHY": ("technical analysis of the financial markets", "murphy"),
    "BOOK_BULKOWSKI": ("encyclopedia of chart patterns", "bulkowski"),
    "BOOK_NISON": ("japanese candlestick charting techniques", "nison"),
    "BOOK_CANDLE_COURSE": ("the candlestick course", "candlestick course"),
    "BOOK_DOUGLAS": ("trading in the zone", "douglas"),
    "BOOK_ELDER": ("trading for a living", "elder"),
    "BULL_ENGULFING": ("bullish engulfing", "engulfing"),
    "BEAR_ENGULFING": ("bearish engulfing",),
    "RECTANGLE": ("rectangle", "box pattern"),
}
for _k, _al in _BOOK_ALIASES.items():
    BOOK_ITEMS[_k]["aliases"] = BOOK_ITEMS[_k]["aliases"] + tuple(x.lower() for x in _al)


# --------------------------------------------------------------------------- #
# access to the book guide
# --------------------------------------------------------------------------- #
def book_groups() -> List[str]:
    return list(BOOK_GROUPS)


def book_keys(group: str) -> List[str]:
    """Keys of one group in a fixed order."""
    return [k for k, v in BOOK_ITEMS.items() if v["group"] == group]


def book_item(key: str) -> Optional[Dict]:
    return BOOK_ITEMS.get(str(key or ""))


def book_title(key: str) -> str:
    it = book_item(key)
    return "" if it is None else it["en"]


def book_rules(key: str) -> List[str]:
    it = book_item(key)
    return [] if it is None else list(it["rules"])


def book_text(key: str) -> str:
    """The full guide of one item in Hindi: title, parts, the invalidation condition and the footer."""
    it = book_item(key)
    if it is None:
        return ""
    parts = [it["hi"], ""]
    for head, body in it["sections"]:
        parts.append("%s: %s" % (head, body))
    parts.append("")
    parts.append("%s: %s" % (it["inv_label"], it["invalid"]))
    parts.append("")
    parts.append(BOOK_FOOT_HI)
    parts.append(BOOK_NOTE_HI)
    return "\n".join(parts)


def book_answer(question) -> str:
    """A short English answer for a chat question about one of the patterns or books, or ''."""
    q = " " + re.sub(r"[^a-z0-9 ]", " ", str(question or "").lower()) + " "
    q = re.sub(r"\s+", " ", q)
    best, size = None, 0
    for it in BOOK_ITEMS.values():
        for a in it["aliases"]:
            a = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", a)).strip()
            if a and (" %s " % a) in q and len(a) > size:
                best, size = it, len(a)
    if best is None:
        return ""
    return "%s Open the LEARN tab, Book Knowledge, for the Hindi guide, the tick list and the invalidation rule. " \
           "A pattern is a tendency, not a promise: any trade can lose money." % best["note_en"]
