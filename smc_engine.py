# -*- coding: utf-8 -*-
"""smc_engine.py - chart structure analysis for the TECH tab. Pure Python (no numpy), no network, no order.

Ported in spirit from the Market Intelligence Terminal analytics (rules documented below), rewritten for this app:
  * indicators      EMA, Wilder RMA, ATR14, RSI14 (causal: a value at bar i uses bars 0..i only)
  * swings          fractal swing highs and lows (left 3, right 3). A swing is CONFIRMED only after `right` bars.
  * structure       BOS and CHoCH, close-based (a wick does not count)
  * order blocks    last opposite candle before a displacement leg that broke structure; fresh, mitigated, invalidated
  * fair value gaps three-candle gaps of at least 0.10 ATR
  * liquidity       equal highs / lows pools and sweeps (wick through a swing, close back inside)
  * premium / discount, support and resistance clusters
  * multi-timeframe trend with transparent weights (1m, 3m, 5m, 15m, 1h) and an honest "conflicted" flag.
    The app feed holds 400 one-minute candles, so 15m and 1h usually say "not enough candles" (each needs 60 bars).
  * scanner         condition-match score. It is NOT a profit prediction.

Non-repainting: an item that is confirmed when the engine sees bars [0..n) is reported unchanged when it later sees
[0..n+k). Only its status (fresh -> mitigated -> invalidated) changes. Items that may still change are "developing".

Everything here DESCRIBES candles. It is not advice, not a signal and not a promise. With fewer than MIN_BARS candles
every function returns an error text (NO LIVE DATA is decided by the caller, which never passes stale candles).
"""
import math
from typing import Dict, List, Optional

DISCLAIMER = ("Educational chart reading from the candles on screen. It is not advice, not a signal and not a "
              "promise. Zones and trends can fail.")
MAX_BARS = 400            # only the newest candles are analysed (bounded work on a phone)
MIN_BARS = 20
MTF_MIN_BARS = 60
NAN = float("nan")

PARAMS = {
    "left": 3, "right": 3,           # swing fractal
    "disp_mult": 1.0,                # displacement body >= 1.0 x ATR14
    "ob_lookback": 10,               # bars searched back from the leg extreme for the OB candle
    "fvg_min_atr": 0.10,             # gap >= 0.10 x ATR14
    "eq_tol_atr": 0.10,              # equal highs / lows tolerance
    "vol_mult": 1.5,                 # volume confirmation vs the 20-bar mean
    "sr_tol_atr": 0.50,              # support / resistance clustering
    "history": 300,
}

TIMEFRAMES = (("1m", 1), ("3m", 3), ("5m", 5), ("15m", 15), ("1h", 60))
WEIGHTS = {"1m": 0.10, "3m": 0.15, "5m": 0.20, "15m": 0.25, "1h": 0.30}      # a higher timeframe weighs more
TF_NAMES = {"1m": "1-minute", "3m": "3-minute", "5m": "5-minute", "15m": "15-minute", "1h": "1-hour"}

CONDITIONS = {"unusual_volume": 2.0, "breakout": 2.0, "breakdown": 2.0, "fresh_ob_proximity": 1.5,
              "liquidity_sweep": 1.5, "mtf_alignment": 2.0, "relative_strength": 1.0, "relative_weakness": 1.0,
              "news_reaction": 1.5}
CONDITION_TEXT = {"unusual_volume": "Unusual volume", "breakout": "Close above the 20-bar high",
                  "breakdown": "Close below the 20-bar low", "fresh_ob_proximity": "Near a fresh order block",
                  "liquidity_sweep": "Liquidity sweep in the last 3 bars", "mtf_alignment": "All timeframes aligned",
                  "relative_strength": "Stronger than the benchmark", "relative_weakness": "Weaker than the benchmark",
                  "news_reaction": "Strong move after news"}


def _nan(x):
    return x != x


# --------------------------------------------------------------------------- #
# indicators
# --------------------------------------------------------------------------- #
def ema_series(x: List[float], n: int) -> List[float]:
    out = [NAN] * len(x)
    if n <= 0 or len(x) < n:
        return out
    a = 2.0 / (n + 1)
    out[n - 1] = sum(x[:n]) / n
    for i in range(n, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def rma_series(x: List[float], n: int) -> List[float]:
    """Wilder's moving average."""
    out = [NAN] * len(x)
    if n <= 0 or len(x) < n:
        return out
    out[n - 1] = sum(x[:n]) / n
    for i in range(n, len(x)):
        out[i] = (out[i - 1] * (n - 1) + x[i]) / n
    return out


def true_range(h: List[float], l: List[float], c: List[float]) -> List[float]:
    out = []
    for i in range(len(c)):
        pc = c[i - 1] if i else c[0]
        out.append(max(h[i] - l[i], abs(h[i] - pc), abs(l[i] - pc)))
    return out


def atr_series(h: List[float], l: List[float], c: List[float], n: int = 14) -> List[float]:
    tr = true_range(h, l, c)
    a = rma_series(tr, n)
    out, run = [], 0.0
    for i, t in enumerate(tr):
        run += t
        out.append(run / (i + 1) if _nan(a[i]) else a[i])      # early bars: running mean of the true range
    return out


def rsi_series(c: List[float], n: int = 14) -> List[float]:
    d = [0.0] + [c[i] - c[i - 1] for i in range(1, len(c))]
    up = rma_series([max(v, 0.0) for v in d], n)
    dn = rma_series([max(-v, 0.0) for v in d], n)
    out = [NAN] * len(c)
    for i in range(n - 1, len(c)):
        if _nan(up[i]) or _nan(dn[i]):
            continue
        out[i] = 100.0 if dn[i] == 0 else 100.0 - 100.0 / (1.0 + up[i] / dn[i])
    return out


# --------------------------------------------------------------------------- #
# swings
# --------------------------------------------------------------------------- #
class Swing:
    __slots__ = ("idx", "kind", "price", "confirm_idx", "label")

    def __init__(self, idx, kind, price, confirm_idx):
        self.idx, self.kind, self.price, self.confirm_idx, self.label = idx, kind, price, confirm_idx, None


def find_swings(h: List[float], l: List[float], left: int, right: int):
    """(confirmed swings, developing swings). A developing swing has fewer than `right` bars to its right."""
    n = len(h)
    confirmed, developing = [], []
    for i in range(left, n):
        lh, ll = max(h[i - left:i]), min(l[i - left:i])
        rh, rl = h[i + 1:i + right + 1], l[i + 1:i + right + 1]
        complete = i + right < n
        if h[i] > lh and (not rh or h[i] >= max(rh)):
            (confirmed if complete else developing).append(Swing(i, "high", float(h[i]), i + right))
        if l[i] < ll and (not rl or l[i] <= min(rl)):
            (confirmed if complete else developing).append(Swing(i, "low", float(l[i]), i + right))
    prev = {"high": None, "low": None}
    for s in confirmed:
        p = prev[s.kind]
        if p is not None:
            if s.kind == "high":
                s.label = "HH" if s.price > p.price else "LH"
            else:
                s.label = "HL" if s.price > p.price else "LL"
        prev[s.kind] = s
    return confirmed, developing


def _vol_ratio(v: List[float], t: int) -> Optional[float]:
    if t < 5:
        return None
    window = v[max(0, t - 20):t]
    if not window or sum(window) == 0:
        return None
    return float(v[t] / (sum(window) / len(window)))


def _sw(s: Swing, ts: List[float]) -> Dict:
    return {"idx": s.idx, "time": int(ts[s.idx]), "kind": s.kind, "price": s.price, "label": s.label,
            "confirm_time": int(ts[s.confirm_idx]) if s.confirm_idx < len(ts) else None}


# --------------------------------------------------------------------------- #
# the analysis
# --------------------------------------------------------------------------- #
def analyze(candles, symbol: str = "", tf: str = "") -> Dict:
    """Full structure analysis of the newest MAX_BARS candles. Returns {"error": text} when there is too little data."""
    try:
        cs = [c for c in list(candles)[-MAX_BARS:] if _good(c)]
        p = PARAMS
        n = len(cs)
        if n < MIN_BARS:
            return {"error": "need at least %d candles (have %d)" % (MIN_BARS, n), "bars": n}
        ts = [float(c.t) for c in cs]
        o = [float(c.o) for c in cs]
        h = [float(c.h) for c in cs]
        l = [float(c.l) for c in cs]
        cl = [float(c.c) for c in cs]
        v = [float(getattr(c, "v", 0.0) or 0.0) for c in cs]
        a = atr_series(h, l, cl, 14)
        swings, developing = find_swings(h, l, p["left"], p["right"])
        by_confirm = {}
        for s in swings:
            by_confirm.setdefault(s.confirm_idx, []).append(s)

        events, obs = [], []
        trend = 0
        act_hi = act_lo = None
        ob_seen = set()
        for t in range(n):
            for s in by_confirm.get(t - 1, []):          # confirmed at the close of t-1, usable from bar t
                if s.kind == "high":
                    act_hi = s
                else:
                    act_lo = s
            for direction, sw in ((1, act_hi), (-1, act_lo)):
                if sw is None:
                    continue
                broke = cl[t] > sw.price if direction == 1 else cl[t] < sw.price
                if not broke:
                    continue
                kind = "CHoCH" if trend == -direction else "BOS"
                vr = _vol_ratio(v, t)
                events.append({"idx": t, "time": int(ts[t]), "type": kind,
                               "direction": "bullish" if direction == 1 else "bearish", "level": sw.price,
                               "swing_idx": sw.idx, "swing_time": int(ts[sw.idx]),
                               "volume_ratio": None if vr is None else round(vr, 2),
                               "volume_confirmed": None if vr is None else vr >= p["vol_mult"],
                               "initial": trend == 0})
                trend = direction
                ob = _order_block(o, h, l, cl, v, ts, a, sw.idx, t, direction)
                if ob and ob["_j"] not in ob_seen:
                    ob_seen.add(ob["_j"])
                    ob["structure_event"] = kind
                    obs.append(ob)
                if direction == 1:
                    act_hi = None
                else:
                    act_lo = None

        last, last_atr = cl[-1], a[-1]
        for ob in obs:
            _zone_status(ob, h, l, cl, ts, ob["_t"], fvg=False)
            _distance(ob, last, last_atr)
            ob.pop("_j")
            ob.pop("_t")
        fvgs = _fvgs(h, l, cl, ts, a)
        for z in fvgs:
            _distance(z, last, last_atr)
        pools, sweeps = _liquidity(swings, h, l, cl, ts, a)
        pd_zone = _premium_discount(swings, last)
        levels = _sr_levels(swings, last, last_atr, n)
        cut = ts[max(0, n - p["history"])]
        return {
            "symbol": symbol, "tf": tf, "bars": n, "last_close": last, "atr14": round(last_atr, 6),
            "trend": {1: "bullish", -1: "bearish", 0: "undefined"}[trend],
            "swings": [_sw(s, ts) for s in swings if ts[s.idx] >= cut],
            "developing_swings": [dict(_sw(s, ts), status="developing") for s in developing],
            "structure_events": [e for e in events if e["time"] >= cut],
            "order_blocks": [z for z in obs if z["formation_time"] >= cut or z["status"] != "invalidated"],
            "fvgs": [z for z in fvgs if z["status"] != "invalidated"][-25:],
            "liquidity_pools": pools[-12:],
            "sweeps": [s for s in sweeps if s["time"] >= cut],
            "premium_discount": pd_zone,
            "levels": levels,
            "times": [int(x) for x in ts],
            "disclaimer": DISCLAIMER,
        }
    except Exception as exc:                                    # a chart that cannot be read is never invented
        return {"error": "analysis failed: %s" % exc, "bars": 0}


def _good(c) -> bool:
    try:
        vals = (c.t, c.o, c.h, c.l, c.c)
        return all(math.isfinite(float(x)) for x in vals) and float(c.h) >= float(c.l) and float(c.c) > 0
    except Exception:
        return False


def _order_block(o, h, l, cl, v, ts, a, s_idx, t, direction):
    """Order block = last opposite-colour candle before the displacement leg that broke structure."""
    p = PARAMS
    seg = range(s_idx, t + 1)
    if direction == 1:
        m = min(seg, key=lambda k: l[k])
    else:
        m = max(seg, key=lambda k: h[k])
    j = None
    for k in range(m, max(-1, m - p["ob_lookback"] - 1), -1):
        if (direction == 1 and cl[k] < o[k]) or (direction == -1 and cl[k] > o[k]):
            j = k
            break
    if j is None:
        return None
    disp = [((cl[k] - o[k]) * direction) / a[k] for k in range(j + 1, t + 1) if a[k] > 0]
    if not disp or max(disp) < p["disp_mult"]:
        return None                                              # no displacement -> not an order block
    has_fvg = any((l[k] > h[k - 2]) if direction == 1 else (h[k] < l[k - 2]) for k in range(max(j + 2, 2), t + 1))
    vr = _vol_ratio(v, t)
    top, bot = float(h[j]), float(l[j])
    bull = direction == 1
    return {"_j": j, "_t": t, "kind": "order_block", "direction": "bullish" if bull else "bearish",
            "top": top, "bottom": bot, "origin_idx": j, "origin_time": int(ts[j]), "formation_idx": t,
            "formation_time": int(ts[t]), "displacement_atr": round(max(disp), 2), "has_fvg": bool(has_fvg),
            "volume_confirmed": None if vr is None else vr >= p["vol_mult"],
            "confirmation": "Confirmed at the close of the break bar: close beyond the swing, body %.2f x ATR14 (needs at least %.1f)"
                            % (max(disp), p["disp_mult"]),
            "invalidation": "Close %s %.2f" % ("below" if bull else "above", bot if bull else top),
            "invalidation_price": bot if bull else top}


def _zone_status(z, h, l, cl, ts, start, fvg):
    bull = z["direction"] == "bullish"
    z["status"], z["mitigated_time"], z["invalidated_time"] = "fresh", None, None
    for k in range(start + 1, len(cl)):
        touched = l[k] <= z["top"] if bull else h[k] >= z["bottom"]
        if fvg:
            broken = l[k] <= z["bottom"] if bull else h[k] >= z["top"]     # gap fully filled
        else:
            broken = cl[k] < z["bottom"] if bull else cl[k] > z["top"]
        if touched and z["mitigated_time"] is None:
            z["mitigated_time"] = int(ts[k])
            z["status"] = "mitigated"
        if broken:
            z["invalidated_time"] = int(ts[k])
            z["status"] = "invalidated"
            return


def _distance(z, price, a):
    if z["bottom"] <= price <= z["top"]:
        d = 0.0
    elif price > z["top"]:
        d = price - z["top"]
    else:
        d = price - z["bottom"]
    z["distance_pct"] = round(d / price * 100, 2) if price else None
    z["distance_atr"] = round(d / a, 2) if a else None
    z["price_inside"] = d == 0.0


def _fvgs(h, l, cl, ts, a):
    out = []
    p = PARAMS
    for i in range(2, len(cl)):
        for bull in (True, False):
            lo, hi = (h[i - 2], l[i]) if bull else (h[i], l[i - 2])
            if hi - lo <= 0 or hi - lo < p["fvg_min_atr"] * a[i]:
                continue
            z = {"kind": "fvg", "direction": "bullish" if bull else "bearish", "top": float(hi), "bottom": float(lo),
                 "origin_idx": i - 1, "origin_time": int(ts[i - 1]), "formation_idx": i, "formation_time": int(ts[i]),
                 "size_atr": round((hi - lo) / a[i], 2) if a[i] else None,
                 "confirmation": "Confirmed at the close of the third candle of the 3-bar pattern",
                 "invalidation": "Gap fully filled: price trades %s %.2f" % ("below" if bull else "above", lo if bull else hi),
                 "invalidation_price": float(lo if bull else hi)}
            _zone_status(z, h, l, cl, ts, i, fvg=True)
            out.append(z)
    return out


def _liquidity(swings, h, l, cl, ts, a):
    pools, sweeps = [], []
    n = len(cl)
    p = PARAMS
    for kind in ("high", "low"):
        ss = [s for s in swings if s.kind == kind]
        for s in ss:                                             # sweep: wick through the swing, close back inside
            for k in range(s.confirm_idx + 1, n):
                through = h[k] > s.price if kind == "high" else l[k] < s.price
                if not through:
                    continue
                closed_back = cl[k] < s.price if kind == "high" else cl[k] > s.price
                if closed_back:
                    sweeps.append({"idx": k, "time": int(ts[k]), "side": "buy-side" if kind == "high" else "sell-side",
                                   "direction": "bearish" if kind == "high" else "bullish", "level": s.price,
                                   "description": "Wick %s swing %s %.2f and close back %s"
                                                  % ("above" if kind == "high" else "below", kind, s.price,
                                                     "below" if kind == "high" else "above")})
                break
        for x, y in zip(ss, ss[1:]):                             # equal highs / lows
            tol = p["eq_tol_atr"] * a[y.idx]
            if abs(x.price - y.price) > tol:
                continue
            level = max(x.price, y.price) if kind == "high" else min(x.price, y.price)
            status, when = "untouched", None
            for k in range(y.confirm_idx + 1, n):
                if (h[k] > level) if kind == "high" else (l[k] < level):
                    back = cl[k] < level if kind == "high" else cl[k] > level
                    status, when = ("swept" if back else "taken"), int(ts[k])
                    break
            pools.append({"type": "equal_highs" if kind == "high" else "equal_lows", "level": level,
                          "idx": [x.idx, y.idx], "confirmed_time": int(ts[y.confirm_idx]) if y.confirm_idx < n else None,
                          "status": status, "status_time": when})
    pools.sort(key=lambda d: d["confirmed_time"] or 0)
    sweeps.sort(key=lambda d: d["time"])
    return pools, sweeps


def _premium_discount(swings, price):
    hi = next((s for s in reversed(swings) if s.kind == "high"), None)
    lo = next((s for s in reversed(swings) if s.kind == "low"), None)
    if not hi or not lo or hi.price <= lo.price:
        return None
    eq = (hi.price + lo.price) / 2
    pos = (price - lo.price) / (hi.price - lo.price) * 100
    zone = "premium" if price > eq else "discount" if price < eq else "equilibrium"
    if pos > 100 or pos < 0:
        zone = "outside range (above)" if pos > 100 else "outside range (below)"
    return {"range_high": hi.price, "range_low": lo.price, "equilibrium": eq, "position_pct": round(pos, 1), "zone": zone}


def _sr_levels(swings, price, a, n):
    p = PARAMS
    pts = sorted(s.price for s in swings if s.idx >= n - 3 * p["history"])
    clusters = []
    for x in pts:
        if clusters and x - clusters[-1][0] <= p["sr_tol_atr"] * a:    # complete linkage: no chaining
            clusters[-1].append(x)
        else:
            clusters.append([x])
    lv = []
    for c in clusters:
        if len(c) < 2:
            continue
        m = sum(c) / len(c)
        lv.append({"price": round(m, 6), "touches": len(c), "type": "resistance" if m > price else "support"})
    sup = sorted([x for x in lv if x["type"] == "support"], key=lambda x: -x["price"])[:3]
    res = sorted([x for x in lv if x["type"] == "resistance"], key=lambda x: x["price"])[:3]
    return res[::-1] + sup


# --------------------------------------------------------------------------- #
# multi-timeframe trend
# --------------------------------------------------------------------------- #
def trend_label(x: float) -> str:
    if x >= 0.6:
        return "strong bullish"
    if x >= 0.2:
        return "bullish"
    if x <= -0.6:
        return "strong bearish"
    if x <= -0.2:
        return "bearish"
    return "neutral"


def timeframe_view(candles, tf: str) -> Dict:
    """Trend score of one timeframe: s = 0.5 structure + 0.3 EMA alignment + 0.2 momentum (each between -1 and 1)."""
    cs = [c for c in candles if _good(c)]
    if len(cs) < MTF_MIN_BARS:
        return {"tf": tf, "name": TF_NAMES.get(tf, tf), "available": False, "reason": "only %d bars (need %d)" % (len(cs), MTF_MIN_BARS)}
    smc = analyze(cs, tf=tf)
    if smc.get("error"):
        return {"tf": tf, "name": TF_NAMES.get(tf, tf), "available": False, "reason": smc["error"]}
    cl = [float(c.c) for c in cs][-MAX_BARS:]
    h = [float(c.h) for c in cs][-MAX_BARS:]
    l = [float(c.l) for c in cs][-MAX_BARS:]
    e20, e50 = ema_series(cl, 20), ema_series(cl, 50)
    r = rsi_series(cl, 14)
    a = atr_series(h, l, cl, 14)
    last = cl[-1]
    ev = smc["structure_events"][-1] if smc["structure_events"] else None
    structure = 0 if ev is None else (1 if ev["direction"] == "bullish" else -1)
    if last > e20[-1] > e50[-1]:
        ema_al = 1.0
    elif last < e20[-1] < e50[-1]:
        ema_al = -1.0
    else:
        ema_al = 0.5 if last > e50[-1] else -0.5
    rsi_now = r[-1] if not _nan(r[-1]) else 50.0
    mom = max(-1.0, min(1.0, (rsi_now - 50.0) / 25.0))
    s = 0.5 * structure + 0.3 * ema_al + 0.2 * mom
    comps = [x for x in (structure, ema_al, mom) if abs(x) > 1e-9]
    sign = lambda x: (x > 0) - (x < 0)      # noqa: E731
    agree = (sum(1 for x in comps if sign(x) == sign(s)) / len(comps)) if comps and s != 0 else 0.0
    sup = next((lv for lv in smc["levels"] if lv["type"] == "support"), None)
    res = next((lv for lv in reversed(smc["levels"]) if lv["type"] == "resistance"), None)
    return {"tf": tf, "name": TF_NAMES.get(tf, tf), "available": True, "score": round(s, 3),
            "direction": trend_label(s), "confidence": round(100 * abs(s) * agree),
            "components": {"structure": structure, "ema_alignment": ema_al, "momentum": round(mom, 2)},
            "structure_trend": smc["trend"], "last_event": ev and {"type": ev["type"], "direction": ev["direction"], "level": ev["level"]},
            "rsi14": round(rsi_now, 1), "atr14": round(a[-1], 6),
            "support": sup, "resistance": res, "smc": smc}


def combine(views: List[Dict]) -> Dict:
    avail = [v for v in views if v.get("available")]
    if not avail:
        return {"status": "unavailable", "score": None, "conflicted": False,
                "explanation": "No timeframe has enough candles yet.", "missing_timeframes": [v["tf"] for v in views]}
    wsum = sum(WEIGHTS[v["tf"]] for v in avail)
    score = sum(WEIGHTS[v["tf"]] * v["score"] for v in avail) / wsum
    bulls = [v["name"] for v in avail if v["score"] >= 0.2]
    bears = [v["name"] for v in avail if v["score"] <= -0.2]
    conflicted = bool(bulls and bears)
    status = trend_label(score)
    if conflicted and status.startswith("strong"):
        status = status.replace("strong ", "")                  # a conflicted result is never reported as strong
    if conflicted:
        why = "Bullish: %s. Bearish: %s. The timeframes disagree, so no direction is forced." % (", ".join(bulls), ", ".join(bears))
    else:
        why = "%d of %d timeframes available. Weighted score %+.2f means %s." % (len(avail), len(views), score, status)
    return {"status": status + (" (conflicted)" if conflicted else ""), "score": round(score, 3),
            "conflicted": conflicted, "explanation": why, "weights": dict(WEIGHTS),
            "missing_timeframes": [v["tf"] for v in views if not v.get("available")]}


def market_state(candles, n: int = 20) -> Dict:
    """Trending or sideways? Kaufman efficiency ratio of the last n closes: net move divided by the total path.
    1.0 is a straight line, 0 is going nowhere. Below 0.20 = sideways, 0.35 or more = trending, between = mixed."""
    cs = [c for c in list(candles)[-MAX_BARS:] if _good(c)]
    if len(cs) < n + 1:
        return {"state": "unknown", "efficiency": None, "text": "Not enough candles to tell trending from sideways."}
    cl = [float(c.c) for c in cs][-(n + 1):]
    path = sum(abs(cl[i] - cl[i - 1]) for i in range(1, len(cl)))
    er = abs(cl[-1] - cl[0]) / path if path > 0 else 0.0
    state = "sideways" if er < 0.20 else "trending" if er >= 0.35 else "mixed"
    note = {"sideways": "Price is going nowhere (efficiency %.2f). Trend signals fail more often here, so WAIT is the usual rule.",
            "trending": "Price is moving in one direction (efficiency %.2f). A trend can still reverse.",
            "mixed": "Neither clearly trending nor sideways (efficiency %.2f)."}[state] % er
    return {"state": state, "efficiency": round(er, 3), "text": note}


def mtf_analyze(candles_1m) -> Dict:
    """Trend on every timeframe that has enough candles, built from the 1-minute candles of the HUD symbol."""
    from multi_scan import resample
    base = [c for c in list(candles_1m) if _good(c)]
    views = []
    for tf, minutes in TIMEFRAMES:
        try:
            views.append(timeframe_view(resample(base, minutes), tf))
        except Exception as exc:
            views.append({"tf": tf, "name": TF_NAMES.get(tf, tf), "available": False, "reason": str(exc)})
    return {"timeframes": views, "combined": combine(views), "state": market_state(base), "disclaimer": DISCLAIMER}


# --------------------------------------------------------------------------- #
# scanner: condition-match score
# --------------------------------------------------------------------------- #
def scan_symbol(candles, mtf: Optional[Dict] = None, bench=None, news_items: Optional[List[Dict]] = None,
                lookback: int = 20) -> Dict:
    """score = 100 x (weight of matched conditions) / (weight of conditions that could be evaluated).
    A condition that cannot be evaluated is listed as such and left out. The score is NOT a profit prediction."""
    cs = [c for c in list(candles)[-MAX_BARS:] if _good(c)]
    if len(cs) < lookback + 5:
        return {"score": None, "error": "not enough candles (need %d)" % (lookback + 5)}
    cl = [float(c.c) for c in cs]
    h = [float(c.h) for c in cs]
    l = [float(c.l) for c in cs]
    v = [float(getattr(c, "v", 0.0) or 0.0) for c in cs]
    matched, reasons, not_eval = [], [], []
    ev = {"w": 0.0}

    def check(name, ok, why):
        if ok is None:
            not_eval.append({"condition": name, "reason": why})
            return
        ev["w"] += CONDITIONS[name]
        if ok:
            matched.append(name)
            reasons.append({"condition": name, "detail": why})

    prior_v = v[-lookback - 1:-1]
    if sum(prior_v) == 0:
        check("unusual_volume", None, "volume is not available for this instrument")
    else:
        ratio = v[-1] / (sum(prior_v) / len(prior_v))
        check("unusual_volume", ratio >= 2.0, "last-bar volume %.1fx its %d-bar average (threshold 2.0x)" % (ratio, lookback))
    hh, ll_ = max(h[-lookback - 1:-1]), min(l[-lookback - 1:-1])
    check("breakout", cl[-1] > hh, "close %.4f above the prior %d-bar high %.4f" % (cl[-1], lookback, hh))
    check("breakdown", cl[-1] < ll_, "close %.4f below the prior %d-bar low %.4f" % (cl[-1], lookback, ll_))
    smc = analyze(cs)
    if smc.get("error"):
        check("fresh_ob_proximity", None, smc["error"])
        check("liquidity_sweep", None, smc["error"])
    else:
        near = [z for z in smc["order_blocks"] if z["status"] == "fresh" and z["distance_atr"] is not None
                and abs(z["distance_atr"]) <= 1.0]
        z = near[-1] if near else None
        check("fresh_ob_proximity", bool(z),
              ("price within 1 ATR of a fresh %s order block %.4f to %.4f" % (z["direction"], z["bottom"], z["top"])) if z
              else "no fresh order block within 1 ATR")
        recent = [s for s in smc["sweeps"] if s["idx"] >= len(cl) - 3]
        s = recent[-1] if recent else None
        check("liquidity_sweep", bool(s), ("%s sweep of %.4f in the last 3 bars" % (s["side"], s["level"])) if s
              else "no sweep in the last 3 bars")
    if mtf is None:
        check("mtf_alignment", None, "multi-timeframe analysis not requested")
    else:
        views = [x for x in mtf.get("timeframes", []) if x.get("available")]
        if len(views) < 2:
            check("mtf_alignment", None, "fewer than 2 timeframes have enough candles")
        else:
            signs = {1 if x["score"] > 0 else -1 for x in views if abs(x["score"]) >= 0.2}
            aligned = len(signs) == 1 and all(abs(x["score"]) >= 0.2 for x in views)
            check("mtf_alignment", aligned, ("all %d timeframes %s" % (len(views), "bullish" if signs == {1} else "bearish"))
                  if aligned else "timeframes are not all aligned")
    if bench is None or len(bench) < lookback + 1:
        check("relative_strength", None, "no benchmark candles")
        check("relative_weakness", None, "no benchmark candles")
    else:
        bc = [float(c.c) for c in bench]
        rs = (cl[-1] / cl[-lookback - 1] - bc[-1] / bc[-lookback - 1]) * 100
        check("relative_strength", rs >= 5, "%d-bar return beats the benchmark by %+.1f points (threshold +5)" % (lookback, rs))
        check("relative_weakness", rs <= -5, "%d-bar return trails the benchmark by %+.1f points (threshold -5)" % (lookback, rs))
    if not news_items:
        check("news_reaction", None, "no news items supplied")
    else:
        hits = [n for n in news_items if (n.get("return_pct") or 0) and abs(n["return_pct"]) >= 2 and (n.get("volume_ratio") or 0) >= 2]
        check("news_reaction", bool(hits), "a move of at least 2 percent on at least 2x volume followed the news" if hits
              else "no strong reaction after the news")
    score = round(100 * sum(CONDITIONS[m] for m in matched) / ev["w"]) if ev["w"] else None
    return {"score": score, "matched": matched, "reasons": reasons, "not_evaluated": not_eval,
            "last_close": cl[-1], "change_pct": round((cl[-1] / cl[-2] - 1) * 100, 2) if cl[-2] else None,
            "note": "Condition-match score. It says how many listed conditions are true now. It is NOT a profit prediction."}


# --------------------------------------------------------------------------- #
# plain-language lines (English with a few Hinglish words), used by the TECH tab
# --------------------------------------------------------------------------- #
def plain_trend(status: str) -> str:
    st = str(status).replace(" (conflicted)", "")
    return {"strong bullish": "Trend tezi se upar (strong bullish)", "bullish": "Trend upar ki taraf (bullish)",
            "neutral": "Daam ek range mein (neutral)", "bearish": "Trend neeche ki taraf (bearish)",
            "strong bearish": "Trend tezi se neeche (strong bearish)", "unavailable": "Abhi kaafi candles nahi"}.get(st, st)


def fresh_zones(smc: Dict, limit: int = 4) -> List[Dict]:
    """Fresh order blocks and fair value gaps, nearest to the price first."""
    if not smc or smc.get("error"):
        return []
    zs = [z for z in smc["order_blocks"] + smc["fvgs"] if z["status"] == "fresh"]
    zs.sort(key=lambda z: abs(z.get("distance_pct") or 0))
    return zs[:limit]
