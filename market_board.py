"""market_board.py - logic behind the market cards (no screen code, no network, no keys).

It turns the candles of every scanned market into:
  * one momentum report per market (direction, speed, strength, risk tags, a plain sentence),
  * two separate lists: STRONG momentum and WEAK / HIGH-RISK,
  * the single best chart (for "which chart is best?"),
  * a small, bounded list of markets the user added himself.

Every number comes from real candles that were passed in. With no candles the answer is "NO LIVE DATA".
"""
import math
import re
from typing import Dict, List, Optional, Tuple

NO_LIVE_DATA = "NO LIVE DATA"
MAX_CUSTOM = 40                                    # bounded: the user can add at most 40 markets of his own
_NSE_SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9&\-]{0,19}$")

STRONG, WEAK, RISKY = "STRONG", "WEAK", "HIGH RISK"


# --------------------------------------------------------------------------- #
# adding markets
# --------------------------------------------------------------------------- #
def normalize_symbol(text, market="NSE", known_pairs=None) -> str:
    """The clean symbol, or "" when the text is not a usable market name.
    NSE: letters, digits, & and - (max 20). Forex: only pairs the app has a feed for (known_pairs)."""
    t = str(text or "").strip().upper().replace(" ", "")
    if market == "FX":
        t = t.replace("/", "").replace("_", "").replace("=X", "")
        return t if known_pairs and t in known_pairs else ""
    t = t.replace(".NS", "")
    return t if _NSE_SYMBOL.match(t) else ""


def add_market(custom: List[str], text, market, base: List[str], known_pairs=None) -> Tuple[List[str], str]:
    """(new custom list, plain message). The list is never longer than MAX_CUSTOM and never holds a duplicate."""
    sym = normalize_symbol(text, market, known_pairs)
    out = list(custom or [])
    if not sym:
        if market == "FX":
            return out, "Forex: only these pairs have a feed: %s." % ", ".join(sorted(known_pairs or []))
        return out, "Type the market name with letters and digits only, for example TATAMOTORS."
    if sym in base or sym in out:
        return out, "%s is already in the list." % sym
    if len(out) >= MAX_CUSTOM:
        return out, "The list is full (%d markets). Remove one first." % MAX_CUSTOM
    out.append(sym)
    return out, "%s added. Tap SCAN to read it." % sym


def remove_market(custom: List[str], sym) -> List[str]:
    return [s for s in (custom or []) if s != sym]


def clean_custom(raw, market="NSE", known_pairs=None) -> List[str]:
    """A custom list read from the settings file, made safe: valid names only, no duplicates, bounded."""
    out: List[str] = []
    for item in (raw if isinstance(raw, list) else []):
        if not isinstance(item, str):
            continue
        s = normalize_symbol(item, market, known_pairs)
        if s and s not in out:
            out.append(s)
        if len(out) >= MAX_CUSTOM:
            break
    return out


# --------------------------------------------------------------------------- #
# one market
# --------------------------------------------------------------------------- #
def _closes(candles) -> List[float]:
    return [float(c.c) for c in candles if c is not None and math.isfinite(float(c.c))]


def speed_pct_per_hour(candles, minutes_per_candle=1.0) -> float:
    """How fast the price moves: percent per hour over the last 15 candles. Positive = up, negative = down."""
    cl = _closes(candles)
    if len(cl) < 16 or cl[-16] <= 0:
        return 0.0
    move = (cl[-1] - cl[-16]) / cl[-16] * 100.0
    return move * (60.0 / (15.0 * max(0.5, minutes_per_candle)))


def risk_tags(row: Dict) -> List[str]:
    """Plain reasons why a market is risky to trade right now."""
    tags = []
    if row.get("choppy"):
        tags.append("sideways and noisy")
    if row.get("rsi", 50.0) >= 75.0:
        tags.append("overbought (RSI %.0f), chasing is risky" % row["rsi"])
    if row.get("rsi", 50.0) <= 25.0:
        tags.append("oversold (RSI %.0f), bounce risk" % row["rsi"])
    if row.get("vol_ratio", 1.0) < 0.9:
        tags.append("low volume")
    last = row.get("last", 0.0)
    if last > 0 and row.get("atr", 0.0) / last * 100.0 >= 1.5:
        tags.append("very jumpy (big candles)")
    if row.get("direction") == "FLAT":
        tags.append("no clear trend")
    return tags


def classify_card(row: Dict) -> str:
    """STRONG: clean trend with real strength. HIGH RISK: choppy or stretched. WEAK: everything else."""
    if row.get("quality") == "GOOD":
        return STRONG
    if row.get("choppy") or row.get("rsi", 50.0) >= 75.0 or row.get("rsi", 50.0) <= 25.0:
        return RISKY
    return WEAK


def signal_of(row: Dict) -> str:
    """GREEN for a market that is up, RED for one that is down. Never mixed."""
    return "GREEN" if row.get("day_pct", 0.0) >= 0.0 else "RED"


def motion_words(row: Dict, speed: float) -> str:
    """The movement of a market in simple words."""
    a = abs(speed)
    pace = "tezi se" if a >= 1.0 else "theek-thaak" if a >= 0.3 else "dheere"
    if row.get("direction") == "FLAT" or a < 0.05:
        return "sideways: kahin nahi ja raha"
    return "%s %s" % (pace, "upar chal raha hai" if speed > 0 else "neeche chal raha hai")


def card_report(symbol: str, row: Optional[Dict], candles) -> Dict:
    """Everything one card and its detail pop-up show. With no row the card says NO LIVE DATA."""
    if row is None or not candles:
        return {"symbol": symbol, "live": False, "signal": "NONE", "class": RISKY, "text": NO_LIVE_DATA,
                "motion": NO_LIVE_DATA, "speed": 0.0, "tags": [NO_LIVE_DATA], "price": 0.0, "pct": 0.0, "score": 0.0}
    sp = speed_pct_per_hour(candles)
    tags = risk_tags(row)
    cls = classify_card(row)
    return {"symbol": symbol, "live": True, "signal": signal_of(row), "class": cls, "price": row["last"],
            "pct": row["day_pct"], "speed": sp, "score": row["strength"], "rsi": row["rsi"],
            "vol": row["vol_ratio"], "trend": row["direction"], "tags": tags,
            "motion": motion_words(row, sp),
            "text": "%s | momentum %.0f/100 | speed %+.2f%%/hr | volume %.1fx | RSI %.0f" % (
                row["direction"], row["strength"], sp, row["vol_ratio"], row["rsi"])}


# --------------------------------------------------------------------------- #
# many markets
# --------------------------------------------------------------------------- #
def rank_lists(reports: List[Dict]) -> Tuple[List[Dict], List[Dict]]:
    """(strong, weak_or_risky). Strong: best momentum first. The other list: the most dangerous first."""
    live = [r for r in reports if r["live"]]
    strong = sorted((r for r in live if r["class"] == STRONG), key=lambda r: -r["score"])
    rest = [r for r in live if r["class"] != STRONG]
    rest.sort(key=lambda r: (0 if r["class"] == RISKY else 1, -len(r["tags"]), r["score"]))
    return strong, rest


def best_chart(reports: List[Dict]) -> Optional[Dict]:
    """The single best chart: strongest clean momentum, up or down."""
    strong, _rest = rank_lists(reports)
    return strong[0] if strong else None


def best_text(reports: List[Dict]) -> str:
    """The plain answer to 'which chart is best right now?'."""
    live = [r for r in reports if r["live"]]
    if not live:
        return "%s. Tap SCAN first, then ask again." % NO_LIVE_DATA
    b = best_chart(reports)
    if b is None:
        return "Abhi koi chart saaf nahi hai. Sab weak ya risky hain. WAIT, trade mat karo."
    side = "GREEN" if b["signal"] == "GREEN" else "RED"
    return ("Sabse best chart: %s (%s). Ye %s. Momentum %.0f/100, %+.2f%% aaj. "
            "Ye sirf probability hai, guarantee nahi." % (b["symbol"], side, b["motion"], b["score"], b["pct"]))


def detail_text(rep: Dict) -> str:
    """The long text of the detail pop-up."""
    if not rep["live"]:
        return "%s\n%s. No order is possible without live data." % (rep["symbol"], NO_LIVE_DATA)
    lines = ["%s   %s   %+.2f%%" % (rep["symbol"], "GREEN / BULLISH" if rep["signal"] == "GREEN" else "RED / BEARISH",
                                    rep["pct"]),
             "Chal: %s" % rep["motion"],
             rep["text"],
             "Rating: %s" % rep["class"]]
    if rep["tags"]:
        lines.append("Risk: " + "; ".join(rep["tags"]))
    else:
        lines.append("Risk: no extra warning")
    lines.append("This is a probability, not a promise. Any trade can lose money.")
    return "\n".join(lines)
