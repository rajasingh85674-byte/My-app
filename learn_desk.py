"""learn_desk.py - the practice and learning side of the app.

LEARN -> ANALYZE -> VERIFY -> PRACTICE -> REVIEW -> IMPROVE

Three plain parts, all pure Python (no network, no broker, no key store, no order code):
  * DisciplineGuard: locks PRACTICE after two mistakes in a row or after a 2 percent loss in one day.
    Only the user can unlock it, and not on the same day.
  * LearningTracker: the topics of the knowledge book, a daily progress count, the practice history and a
    performance review. Everything is bounded.
  * cross_check(): three roles (ANALYST, RISK, CHALLENGER) look at one chart analysis and check each other.
    If they disagree the answer is WAIT. It is a talking aid, never a prediction.
A practice entry always needs confirm=True from the user. Nothing here can place a real order.
Also here: calc() (size, loss and reward from capital, entry, stop and target), MistakeJournal, SetupNotes (chart
setups seen in any charting tool, no live data needed) and Checklists (screener criteria, market time and news
memory), PatternChecks and PatternJournal (the Book Knowledge and Pattern Scanner: the user ticks the rules of a
chart pattern, a candle or a book idea on his own chart and saves his own notes and prices), and LearnState which
keeps all of it in one small json file. Nothing here is a promise of profit.
"""
import json
import os
import time
from typing import Dict, List, Optional

from trading_knowledge import (BOOK_ITEMS, MAX_DAILY_LOSS_PCT, MAX_RISK_PCT, NO_LIVE_DATA, RATE_READY_HI, RATE_WAIT_HI,
                               TOPICS, book_rules, position_size, risk_reward)

PRACTICE_ONLY = True                  # fixed: this module can never place a real order
MAX_MISTAKES_IN_A_ROW = 2
MAX_HISTORY = 200
MAX_DAYS = 120


def day_key(ts: Optional[float] = None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(time.time() if ts is None else ts))


# --------------------------------------------------------------------------- #
# discipline guard
# --------------------------------------------------------------------------- #
class DisciplineGuard:
    """Counts mistakes and the loss of the day. It locks PRACTICE; it never touches the real system."""

    def __init__(self, max_daily_loss_pct: float = MAX_DAILY_LOSS_PCT, max_mistakes: int = MAX_MISTAKES_IN_A_ROW):
        self.max_daily_loss_pct = float(max_daily_loss_pct)
        self.max_mistakes = int(max_mistakes)
        self.day = day_key()
        self.day_loss_pct = 0.0
        self.mistakes_in_a_row = 0
        self.locked = False
        self.reason = ""
        self.lock_day = ""

    def _roll(self, ts: Optional[float] = None) -> None:
        d = day_key(ts)
        if d != self.day:                           # a new day: the loss counter restarts, a lock stays until unlocked
            self.day = d
            self.day_loss_pct = 0.0

    def record(self, pnl_pct: float, mistake: bool, ts: Optional[float] = None) -> Dict:
        """pnl_pct is the result of one practice trade in percent of the practice capital (negative = loss)."""
        self._roll(ts)
        try:
            pnl = float(pnl_pct)
        except (TypeError, ValueError):
            pnl = 0.0
        if pnl < 0:
            self.day_loss_pct += -pnl
        self.mistakes_in_a_row = self.mistakes_in_a_row + 1 if mistake else 0
        if not self.locked:
            if self.mistakes_in_a_row >= self.max_mistakes:
                self._lock("%d mistakes in a row. Stop, review, and come back with a clear head." % self.mistakes_in_a_row)
            elif self.day_loss_pct >= self.max_daily_loss_pct:
                self._lock("Daily loss reached %.1f percent (limit %g percent). No more practice today." % (
                    self.day_loss_pct, self.max_daily_loss_pct))
        return self.status()

    def _lock(self, why: str) -> None:
        self.locked, self.reason, self.lock_day = True, why, self.day

    def can_practice(self) -> bool:
        self._roll()
        return not self.locked

    def unlock(self, ts: Optional[float] = None) -> bool:
        """The user unlocks. Not on the day of the lock: the pause is the point."""
        self._roll(ts)
        if not self.locked:
            return True
        if self.lock_day == self.day:
            return False
        self.locked, self.reason, self.lock_day = False, "", ""
        self.mistakes_in_a_row = 0
        return True

    def status(self) -> Dict:
        self._roll()
        return {"locked": self.locked, "reason": self.reason, "day_loss_pct": round(self.day_loss_pct, 2),
                "mistakes_in_a_row": self.mistakes_in_a_row,
                "text": ("PRACTICE LOCKED: " + self.reason) if self.locked else
                        "PRACTICE OPEN. Loss today %.1f%% of %g%%. Mistakes in a row: %d of %d." % (
                            self.day_loss_pct, self.max_daily_loss_pct, self.mistakes_in_a_row, self.max_mistakes)}

    def to_dict(self) -> Dict:
        return {"day": self.day, "day_loss_pct": self.day_loss_pct, "mistakes": self.mistakes_in_a_row,
                "locked": self.locked, "reason": self.reason, "lock_day": self.lock_day}

    @classmethod
    def from_dict(cls, d) -> "DisciplineGuard":
        g = cls()
        if isinstance(d, dict):
            try:
                g.day = str(d.get("day", g.day))[:10]
                g.day_loss_pct = max(0.0, float(d.get("day_loss_pct", 0.0)))
                g.mistakes_in_a_row = max(0, int(d.get("mistakes", 0)))
                g.locked = bool(d.get("locked", False))
                g.reason = str(d.get("reason", ""))[:200]
                g.lock_day = str(d.get("lock_day", ""))[:10]
            except (TypeError, ValueError):
                return cls()
        g._roll()
        return g


# --------------------------------------------------------------------------- #
# learning tracker
# --------------------------------------------------------------------------- #
class LearningTracker:
    """Topics done, progress per day, practice history and a plain review of how the practice went."""

    def __init__(self):
        self.done: Dict[str, str] = {}              # topic -> day it was marked done
        self.days: Dict[str, int] = {}              # day -> topics done that day
        self.history: List[Dict] = []               # practice entries, newest last

    @staticmethod
    def topics() -> List[str]:
        return [t[0] for t in TOPICS]

    def mark_done(self, topic: str, ts: Optional[float] = None) -> bool:
        name = str(topic or "").strip().upper()
        if name not in self.topics() or name in self.done:
            return False
        d = day_key(ts)
        self.done[name] = d
        self.days[d] = self.days.get(d, 0) + 1
        for old in sorted(self.days)[:-MAX_DAYS]:
            del self.days[old]
        return True

    def next_topic(self) -> str:
        for n in self.topics():
            if n not in self.done:
                return n
        return ""

    def progress(self) -> Dict:
        total = len(self.topics())
        n = len([t for t in self.done if t in self.topics()])
        today = self.days.get(day_key(), 0)
        return {"done": n, "total": total, "percent": int(round(100.0 * n / total)) if total else 0,
                "today": today, "next": self.next_topic(),
                "text": "Learned %d of %d topics (%d%%). Today: %d. Next: %s." % (
                    n, total, int(round(100.0 * n / total)) if total else 0, today, self.next_topic() or "all done")}

    def add_practice(self, symbol: str, side: str, entry: float, stop: float, target: float, result_r: float,
                     mistake: bool, note: str = "", confirm: bool = False, ts: Optional[float] = None) -> Dict:
        """Writes one PRACTICE entry (never a real order). It needs confirm=True, given by the user's own CONFIRM."""
        if not confirm:
            return {"ok": False, "why": "Manual CONFIRM is required for every practice entry."}
        if str(side).upper() not in ("BUY", "SELL"):
            return {"ok": False, "why": "side must be BUY or SELL"}
        try:
            row = {"day": day_key(ts), "symbol": str(symbol)[:20].upper(), "side": str(side).upper(),
                   "entry": float(entry), "stop": float(stop), "target": float(target), "r": float(result_r),
                   "mistake": bool(mistake), "note": str(note)[:120], "practice": True}
        except (TypeError, ValueError):
            return {"ok": False, "why": "the numbers are not valid"}
        if row["entry"] == row["stop"]:
            return {"ok": False, "why": "entry and stop-loss cannot be the same: a trade needs a stop"}
        self.history.append(row)
        del self.history[:-MAX_HISTORY]
        return {"ok": True, "entry": row}

    def performance(self) -> Dict:
        h = self.history
        if not h:
            return {"trades": 0, "text": "No practice trades yet. Learn first, then practice."}
        wins = [x for x in h if x["r"] > 0]
        losses = [x for x in h if x["r"] < 0]
        mistakes = [x for x in h if x["mistake"]]
        total_r = sum(x["r"] for x in h)
        avg_win = sum(x["r"] for x in wins) / len(wins) if wins else 0.0
        avg_loss = sum(x["r"] for x in losses) / len(losses) if losses else 0.0
        rate = 100.0 * len(wins) / len(h)
        worst = 0
        run = 0
        for x in h:
            run = run + 1 if x["r"] < 0 else 0
            worst = max(worst, run)
        advice = "Keep the plan. Few trades prove nothing."
        if len(mistakes) * 3 >= len(h):
            advice = "Many mistakes: slow down, follow the checklist before every entry."
        elif total_r < 0:
            advice = "Total is negative: review the losing trades, do not raise the size."
        return {"trades": len(h), "win_rate": round(rate, 1), "total_r": round(total_r, 2), "avg_win_r": round(avg_win, 2),
                "avg_loss_r": round(avg_loss, 2), "mistakes": len(mistakes), "worst_streak": worst,
                "text": "Practice trades %d, win rate %.0f%%, total %.2fR, mistakes %d, longest losing streak %d. %s "
                        "Small samples prove nothing and any trade can lose money." % (
                            len(h), rate, total_r, len(mistakes), worst, advice)}

    def to_dict(self) -> Dict:
        return {"done": dict(self.done), "days": dict(self.days), "history": list(self.history)}

    @classmethod
    def from_dict(cls, d) -> "LearningTracker":
        t = cls()
        if not isinstance(d, dict):
            return t
        names = set(t.topics())
        done = d.get("done", {})
        days = d.get("days", {})
        hist = d.get("history", [])
        if isinstance(done, dict):
            t.done = {str(k): str(v)[:10] for k, v in list(done.items())[:200] if str(k) in names}
        if isinstance(days, dict):
            for k, v in list(days.items())[-MAX_DAYS:]:
                try:
                    t.days[str(k)[:10]] = max(0, int(v))
                except (TypeError, ValueError):
                    pass
        if isinstance(hist, list):
            for x in hist[-MAX_HISTORY:]:
                if isinstance(x, dict) and "r" in x:
                    try:
                        t.history.append({"day": str(x.get("day", ""))[:10], "symbol": str(x.get("symbol", ""))[:20],
                                          "side": str(x.get("side", ""))[:4], "entry": float(x.get("entry", 0)),
                                          "stop": float(x.get("stop", 0)), "target": float(x.get("target", 0)),
                                          "r": float(x["r"]), "mistake": bool(x.get("mistake", False)),
                                          "note": str(x.get("note", ""))[:120], "practice": True})
                    except (TypeError, ValueError):
                        continue
        return t


# --------------------------------------------------------------------------- #
# the three roles that check each other
# --------------------------------------------------------------------------- #
def cross_check(analysis: Dict, capital: float = 0.0) -> Dict:
    """ANALYST states the case, RISK checks the numbers, CHALLENGER argues the other side.
    Any disagreement or missing number gives WAIT. analysis is the dict from trading_knowledge.analyze()."""
    if not isinstance(analysis, dict) or not analysis.get("live"):
        return {"live": False, "verdict": NO_LIVE_DATA, "roles": {},
                "text": "%s. The three agents have nothing to check without live data." % NO_LIVE_DATA}
    trend = analysis.get("trend")
    wait = bool(analysis.get("wait"))
    bull = trend == "UPTREND"
    bear = trend == "DOWNTREND"
    side = "BUY" if bull else ("SELL" if bear else "")
    analyst = ("ANALYST: trend %s, momentum %s, candle %s. %s" % (
        trend, analysis.get("momentum"), analysis.get("pattern"),
        ("Case for a %s idea only after the trigger." % side) if side and not wait else "No clean setup: WAIT."))

    entry = analysis.get("bull_trigger") if bull else analysis.get("bear_trigger")
    stop = analysis.get("bull_stop") if bull else analysis.get("bear_stop")
    risk_ok, risk_text = False, "RISK: no usable entry and stop, so no size can be given."
    if side and entry is not None and stop is not None and entry != stop:
        sized = position_size(capital, MAX_RISK_PCT, entry, stop) if capital and capital > 0 else {"ok": False}
        parts = ["RISK: stop %.4g is %.4g away from the trigger %.4g." % (stop, abs(entry - stop), entry)]
        if sized.get("ok"):
            parts.append("Size for %g%% risk: %d units (loss at the stop about %.2f)." % (
                MAX_RISK_PCT, sized["qty"], sized["real_loss"]))
        else:
            parts.append("Enter a capital to get the size.")
        risk_ok = True
        parts.append("Choose a target with a reason in the chart that gives at least 2R (twice the risk).")
        risk_text = " ".join(parts)

    if side == "BUY":
        challenger = "CHALLENGER: the bearish case wins if price closes below %.4g (that is the invalidation of the idea)." % (
            analysis.get("bull_stop", 0))
    elif side == "SELL":
        challenger = "CHALLENGER: the bullish case wins if price closes above %.4g (that is the invalidation of the idea)." % (
            analysis.get("bear_stop", 0))
    else:
        challenger = "CHALLENGER: both breakouts are possible (up above %.4g, down below %.4g): do not guess." % (
            analysis.get("bull_trigger", 0), analysis.get("bear_trigger", 0))

    agree = bool(side) and (not wait) and risk_ok
    verdict = ("%s IDEA (practice only, after the trigger)" % side) if agree else "WAIT / NO TRADE"
    text = "\n".join([analyst, risk_text, challenger,
                      "Cross-check result: %s. This is a practice aid, not a prediction: any trade can lose money." % verdict])
    return {"live": True, "verdict": verdict, "agree": agree,
            "roles": {"analyst": analyst, "risk": risk_text, "challenger": challenger}, "text": text}


# --------------------------------------------------------------------------- #
# smart calculator
# --------------------------------------------------------------------------- #
def calc(capital, entry, stop, target, risk_pct=MAX_RISK_PCT, lot=1) -> Dict:
    """Size, possible loss and possible reward from the four numbers. The risk is never above MAX_RISK_PCT."""
    try:
        cap, en, st, tg = float(capital), float(entry), float(stop), float(target)
        rp = float(risk_pct)
    except (TypeError, ValueError):
        return {"ok": False, "text": "Enter numbers in all four boxes: capital, entry, stop-loss and target."}
    if rp > MAX_RISK_PCT:
        rp = MAX_RISK_PCT
    if cap <= 0 or en <= 0 or st <= 0 or tg <= 0:
        return {"ok": False, "text": "All four numbers must be above zero."}
    if en == st:
        return {"ok": False, "text": "Entry and stop-loss are the same: a trade needs a stop-loss away from the entry."}
    long_side = en > st
    if (long_side and tg <= en) or ((not long_side) and tg >= en):
        return {"ok": False, "text": "The target is on the wrong side of the entry for this stop-loss."}
    sized = position_size(cap, rp, en, st, lot)
    rr = risk_reward(en, st, tg)
    if not sized.get("ok"):
        return {"ok": False, "rr": rr, "text": "No size: %s." % sized.get("why", "check the numbers")}
    qty = sized["qty"]
    reward = qty * abs(tg - en)
    lines = ["%s idea. Size for %g%% risk: %d units." % ("BUY" if long_side else "SELL", rp, qty),
             "Possible loss at the stop: %.2f (%.2f%% of capital)." % (sized["real_loss"], 100.0 * sized["real_loss"] / cap),
             "Possible reward at the target: %.2f. Reward to risk: %.2fR." % (reward, rr)]
    good = rr is not None and rr >= 2.0
    lines.append("Reward is at least 2R: acceptable on paper." if good else "Reward is below 2R: not acceptable, skip or change the plan.")
    lines.append("Fees, slippage and gaps are not included. Any trade can lose money.")
    return {"ok": True, "qty": qty, "loss": sized["real_loss"], "reward": reward, "rr": rr, "acceptable": good,
            "side": "BUY" if long_side else "SELL", "text": "\n".join(lines)}


# --------------------------------------------------------------------------- #
# journal, setup notes, checklists
# --------------------------------------------------------------------------- #
MAX_JOURNAL = 200
MAX_NOTES = 100
TIMEFRAMES = ("1M", "3M", "5M", "15M", "1H", "4H", "1D")
BIASES = ("BULLISH", "BEARISH", "WAIT")
RULES = ("TREND", "SUPPORT / RESISTANCE", "CANDLE", "BREAKOUT", "RISK AND SIZE", "STOP-LOSS", "NEWS AND TIME",
         "EMOTION", "OTHER")

SETUP_CHECKLIST = (
    "Bigger trend is clear (daily or 1H)",
    "Price is near an important level",
    "Exact trigger is written",
    "Invalidation (where the idea is wrong) is written",
    "Stop-loss is at a logical place",
    "Size keeps the loss within 1 percent",
    "Reward is at least 2R",
    "No big news close by",
    "I am calm, not chasing and not revenge trading",
)
SCREENER_CRITERIA = (
    "Liquid: tight spread, good volume",
    "Clear trend or a clear range",
    "Price near support or resistance, not in the middle",
    "Volume at least normal on the move",
    "Not stretched far from its moving average",
    "No result or event today",
    "Higher and lower timeframe agree",
)
MARKET_MEMORY = (
    "Market hours known: NSE 9:15-15:30, forex London and New York overlap is the most active",
    "Checked today's events: RBI, Fed, CPI, budget, company results, expiry day",
    "Checked holiday and settlement calendar",
    "Opening 15-30 minutes: no rush, let the range form",
    "Midday is often quiet and choppy: fewer trades",
    "Decided today's maximum trades and maximum loss before the open",
)


def _clean(text, n) -> str:
    return " ".join(str(text or "").split())[:n]


class MistakeJournal:
    """Which rule was practised, how much risk was used and where the mistake was. Bounded."""

    def __init__(self):
        self.entries: List[Dict] = []

    def add(self, rule: str, risk_pct, mistake: str, lesson: str = "", ts: Optional[float] = None) -> Dict:
        rule = str(rule or "").upper()
        if rule not in RULES:
            rule = "OTHER"
        try:
            rp = max(0.0, float(risk_pct))
        except (TypeError, ValueError):
            return {"ok": False, "why": "risk must be a number"}
        what = _clean(mistake, 160)
        if not what:
            return {"ok": False, "why": "write what went wrong, even in a few words"}
        row = {"day": day_key(ts), "rule": rule, "risk_pct": round(rp, 2), "over_risk": rp > MAX_RISK_PCT,
               "mistake": what, "lesson": _clean(lesson, 160)}
        self.entries.append(row)
        del self.entries[:-MAX_JOURNAL]
        return {"ok": True, "entry": row}

    def summary(self) -> str:
        if not self.entries:
            return "Journal is empty. Write each mistake: it is the cheapest lesson."
        count: Dict[str, int] = {}
        for e in self.entries:
            count[e["rule"]] = count.get(e["rule"], 0) + 1
        top = sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        over = len([e for e in self.entries if e["over_risk"]])
        last = self.entries[-1]
        return "%d entries. Most mistakes: %s. Risk above %g%%: %d times. Last: %s (%s)." % (
            len(self.entries), ", ".join("%s x%d" % kv for kv in top), MAX_RISK_PCT, over, last["mistake"], last["rule"])

    def to_dict(self) -> Dict:
        return {"entries": list(self.entries)}

    @classmethod
    def from_dict(cls, d) -> "MistakeJournal":
        j = cls()
        for x in (d.get("entries", []) if isinstance(d, dict) else [])[-MAX_JOURNAL:]:
            if isinstance(x, dict):
                try:
                    rp = float(x.get("risk_pct", 0))
                    j.entries.append({"day": str(x.get("day", ""))[:10], "rule": str(x.get("rule", "OTHER"))[:30],
                                      "risk_pct": rp, "over_risk": rp > MAX_RISK_PCT,
                                      "mistake": _clean(x.get("mistake", ""), 160), "lesson": _clean(x.get("lesson", ""), 160)})
                except (TypeError, ValueError):
                    continue
        return j


class SetupNotes:
    """A place to write down a setup seen on any chart (TradingView or other), with its timeframe and the checklist.
    No prices are fetched and no order exists here: the levels are only text the user types."""

    def __init__(self):
        self.notes: List[Dict] = []

    @staticmethod
    def rate(checks) -> Dict:
        n = len(SETUP_CHECKLIST)
        ticked = [bool(checks[i]) if i < len(checks) else False for i in range(n)]
        k = sum(ticked)
        ready = k == n
        return {"ticked": k, "total": n, "ready": ready,
                "text": "READY FOR PRACTICE (all %d checks done)" % n if ready else "WAIT: %d of %d checks done" % (k, n)}

    def add(self, symbol: str, tool: str, timeframe: str, bias: str, trigger: str, invalidation: str, note: str,
            checks, ts: Optional[float] = None) -> Dict:
        tf = str(timeframe or "").upper()
        if tf not in TIMEFRAMES:
            return {"ok": False, "why": "timeframe must be one of %s" % ", ".join(TIMEFRAMES)}
        bias = str(bias or "").upper()
        if bias not in BIASES:
            return {"ok": False, "why": "bias must be BULLISH, BEARISH or WAIT"}
        sym = _clean(symbol, 20).upper()
        if not sym:
            return {"ok": False, "why": "write the symbol or pair"}
        if bias != "WAIT" and not (_clean(trigger, 140) and _clean(invalidation, 140)):
            return {"ok": False, "why": "a bullish or bearish note needs a trigger and an invalidation"}
        r = self.rate(list(checks or []))
        row = {"day": day_key(ts), "symbol": sym, "tool": _clean(tool, 30) or "chart", "tf": tf, "bias": bias,
               "trigger": _clean(trigger, 140), "invalidation": _clean(invalidation, 140), "note": _clean(note, 200),
               "checked": r["ticked"], "ready": r["ready"]}
        self.notes.append(row)
        del self.notes[:-MAX_NOTES]
        return {"ok": True, "entry": row, "rating": r}

    def to_dict(self) -> Dict:
        return {"notes": list(self.notes)}

    @classmethod
    def from_dict(cls, d) -> "SetupNotes":
        s = cls()
        for x in (d.get("notes", []) if isinstance(d, dict) else [])[-MAX_NOTES:]:
            if isinstance(x, dict) and x.get("tf") in TIMEFRAMES and x.get("bias") in BIASES:
                try:
                    s.notes.append({"day": str(x.get("day", ""))[:10], "symbol": _clean(x.get("symbol", ""), 20),
                                    "tool": _clean(x.get("tool", ""), 30), "tf": x["tf"], "bias": x["bias"],
                                    "trigger": _clean(x.get("trigger", ""), 140),
                                    "invalidation": _clean(x.get("invalidation", ""), 140),
                                    "note": _clean(x.get("note", ""), 200), "checked": int(x.get("checked", 0)),
                                    "ready": bool(x.get("ready", False))})
                except (TypeError, ValueError):
                    continue
        return s


class Checklists:
    """Three daily checklists. The ticks belong to one day and start empty the next day."""

    SETS = {"SETUP": SETUP_CHECKLIST, "SCREENER": SCREENER_CRITERIA, "MARKET": MARKET_MEMORY}

    def __init__(self):
        self.day = day_key()
        self.ticks: Dict[str, List[bool]] = {k: [False] * len(v) for k, v in self.SETS.items()}

    def _roll(self) -> None:
        d = day_key()
        if d != self.day:
            self.__init__()

    def set_tick(self, which: str, index: int, value: bool) -> bool:
        self._roll()
        if which not in self.SETS or not (0 <= int(index) < len(self.SETS[which])):
            return False
        self.ticks[which][int(index)] = bool(value)
        return True

    def get(self, which: str) -> List[bool]:
        self._roll()
        return list(self.ticks.get(which, []))

    def clear(self, which: str) -> None:
        if which in self.SETS:
            self.ticks[which] = [False] * len(self.SETS[which])

    def text(self, which: str) -> str:
        t = self.get(which)
        return "%d of %d done" % (sum(t), len(t))

    def to_dict(self) -> Dict:
        return {"day": self.day, "ticks": {k: list(v) for k, v in self.ticks.items()}}

    @classmethod
    def from_dict(cls, d) -> "Checklists":
        c = cls()
        if isinstance(d, dict) and str(d.get("day", "")) == c.day and isinstance(d.get("ticks"), dict):
            for k, size in ((k, len(v)) for k, v in cls.SETS.items()):
                row = d["ticks"].get(k)
                if isinstance(row, list) and len(row) == size:
                    c.ticks[k] = [bool(x) for x in row]
        return c


MAX_PATTERN_NOTES = 100


class PatternChecks:
    """The ticks of the Book Knowledge guide. One list of ticks per item (pattern, candle, book idea). The user ticks by
    hand after looking at his own chart: nothing here reads a price or detects anything."""

    def __init__(self):
        self.ticks: Dict[str, List[bool]] = {}

    @staticmethod
    def valid_key(key) -> bool:
        return str(key) in BOOK_ITEMS

    def get(self, key: str) -> List[bool]:
        n = len(book_rules(key))
        row = self.ticks.get(str(key), [])
        return [bool(row[i]) if i < len(row) else False for i in range(n)]

    def set_tick(self, key: str, index: int, value: bool) -> bool:
        if not self.valid_key(key):
            return False
        n = len(book_rules(key))
        if not (0 <= int(index) < n):
            return False
        row = self.get(key)
        row[int(index)] = bool(value)
        self.ticks[str(key)] = row
        return True

    def clear(self, key: str) -> None:
        self.ticks.pop(str(key), None)

    def rate(self, key: str) -> Dict:
        t = self.get(key)
        k, n = sum(t), len(t)
        ready = n > 0 and k == n
        return {"ticked": k, "total": n, "ready": ready,
                "text": ("ALL RULES TICKED (%d of %d): ready for practice only" % (k, n)) if ready else
                        ("WAIT: %d of %d rules ticked" % (k, n)),
                "text_hi": (RATE_READY_HI if ready else RATE_WAIT_HI) % (n, k)}

    def to_dict(self) -> Dict:
        return {k: list(v) for k, v in self.ticks.items()}

    @classmethod
    def from_dict(cls, d) -> "PatternChecks":
        c = cls()
        if isinstance(d, dict):
            for k, row in list(d.items())[:100]:
                if cls.valid_key(k) and isinstance(row, list) and len(row) == len(book_rules(k)):
                    c.ticks[str(k)] = [bool(x) for x in row]
        return c


class PatternJournal:
    """The practice journal of the pattern guide: the item, the timeframe, the prices and notes the user typed, how many
    rules were ticked and his own invalidation level. Saving needs the user's CONFIRM and a written invalidation.
    It is a note, never an order."""

    def __init__(self):
        self.entries: List[Dict] = []

    def add(self, key: str, timeframe: str, price_note: str, note: str, invalidation: str, ticks, confirm: bool = False,
            symbol: str = "", ts: Optional[float] = None) -> Dict:
        if not confirm:
            return {"ok": False, "why": "Manual CONFIRM is required for every practice entry."}
        item = BOOK_ITEMS.get(str(key))
        if item is None:
            return {"ok": False, "why": "choose a pattern, candle or book idea first"}
        tf = str(timeframe or "").upper()
        if tf not in TIMEFRAMES:
            return {"ok": False, "why": "timeframe must be one of %s" % ", ".join(TIMEFRAMES)}
        inv = _clean(invalidation, 140)
        if not inv:
            return {"ok": False, "why": "write your invalidation level: where the idea is proven wrong"}
        total = len(item["rules"])
        flags = [bool(ticks[i]) if i < len(ticks) else False for i in range(total)]
        k = sum(flags)
        row = {"day": day_key(ts), "key": item["key"], "name": item["en"], "symbol": _clean(symbol, 20).upper(),
               "tf": tf, "prices": _clean(price_note, 120), "note": _clean(note, 200), "invalidation": inv,
               "ticked": k, "total": total, "ready": total > 0 and k == total, "practice": True}
        self.entries.append(row)
        del self.entries[:-MAX_PATTERN_NOTES]
        return {"ok": True, "entry": row}

    def summary(self) -> str:
        if not self.entries:
            return "No pattern notes yet."
        last = self.entries[-1]
        ready = len([e for e in self.entries if e["ready"]])
        return "%d pattern notes (%d with all rules ticked). Last: %s %s, %d of %d rules." % (
            len(self.entries), ready, last["name"], last["tf"], last["ticked"], last["total"])

    def to_dict(self) -> Dict:
        return {"entries": list(self.entries)}

    @classmethod
    def from_dict(cls, d) -> "PatternJournal":
        j = cls()
        for x in (d.get("entries", []) if isinstance(d, dict) else [])[-MAX_PATTERN_NOTES:]:
            if isinstance(x, dict) and x.get("key") in BOOK_ITEMS and x.get("tf") in TIMEFRAMES:
                try:
                    j.entries.append({"day": str(x.get("day", ""))[:10], "key": x["key"],
                                      "name": BOOK_ITEMS[x["key"]]["en"], "symbol": _clean(x.get("symbol", ""), 20),
                                      "tf": x["tf"], "prices": _clean(x.get("prices", ""), 120),
                                      "note": _clean(x.get("note", ""), 200),
                                      "invalidation": _clean(x.get("invalidation", ""), 140),
                                      "ticked": int(x.get("ticked", 0)), "total": int(x.get("total", 0)),
                                      "ready": bool(x.get("ready", False)), "practice": True})
                except (TypeError, ValueError):
                    continue
        return j


def market_phase(hour: int, minute: int, weekday: int) -> str:
    """A reminder for the NSE phase at an Indian time (weekday 0 = Monday). It is only a reminder, not data."""
    if weekday >= 5:
        return "NSE is closed on weekends. Use the day to learn and review."
    t = hour * 60 + minute
    if t < 9 * 60:
        return "Before the open: check news and events, write today's plan and limits."
    if t < 9 * 60 + 15:
        return "Pre-open (9:00-9:15): no practice entries, just watch."
    if t < 10 * 60:
        return "Opening phase: jumpy, fake breakouts are common. Let the range form."
    if t < 12 * 60:
        return "Morning: the trend often shows up. Look for pullbacks, wait for confirmation."
    if t < 14 * 60:
        return "Midday: often quiet and choppy. Fewer trades, more WAIT."
    if t <= 15 * 60 + 30:
        return "Closing phase: activity and volatility can rise. Be careful with new ideas."
    return "NSE is closed. Review today's practice and write the journal."


# --------------------------------------------------------------------------- #
# one state object and one small file
# --------------------------------------------------------------------------- #
class LearnState:
    """Guard, tracker, journal, notes and checklists together. save() writes one small json file."""

    def __init__(self, path: str = ""):
        self.path = path
        self.guard = DisciplineGuard()
        self.tracker = LearningTracker()
        self.journal = MistakeJournal()
        self.notes = SetupNotes()
        self.checks = Checklists()
        self.pticks = PatternChecks()
        self.patterns = PatternJournal()
        self.last_error = ""
        self.load()

    def load(self) -> None:
        if not self.path or not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError) as exc:
            self.last_error = "learn file not read: %s" % str(exc)[:60]
            return
        if not isinstance(d, dict):
            return
        self.guard = DisciplineGuard.from_dict(d.get("guard"))
        self.tracker = LearningTracker.from_dict(d.get("tracker"))
        self.journal = MistakeJournal.from_dict(d.get("journal"))
        self.notes = SetupNotes.from_dict(d.get("notes"))
        self.checks = Checklists.from_dict(d.get("checks"))
        self.pticks = PatternChecks.from_dict(d.get("pticks"))
        self.patterns = PatternJournal.from_dict(d.get("patterns"))

    def save(self) -> bool:
        if not self.path:
            return False
        data = {"guard": self.guard.to_dict(), "tracker": self.tracker.to_dict(), "journal": self.journal.to_dict(),
                "notes": self.notes.to_dict(), "checks": self.checks.to_dict(),
                "pticks": self.pticks.to_dict(), "patterns": self.patterns.to_dict()}
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(tmp, self.path)
            self.last_error = ""
            return True
        except OSError as exc:
            self.last_error = "learn file not saved: %s" % str(exc)[:60]
            return False

    def save_pattern_note(self, key, timeframe, price_note, note, invalidation, symbol="", confirm=False) -> Dict:
        """Saves one pattern note with the ticks of that item. It needs the user's CONFIRM. It is a review note, so it is
        allowed while PRACTICE is locked (reviewing is what a lock asks for); it never opens a practice entry."""
        res = self.patterns.add(key, timeframe, price_note, note, invalidation, self.pticks.get(key), confirm=confirm,
                                symbol=symbol)
        if res.get("ok"):
            self.pticks.clear(key)
            self.save()
        return res

    def practice(self, symbol, side, entry, stop, target, result_r, mistake, note="", confirm=False) -> Dict:
        """One practice entry. It needs the user's CONFIRM and an open guard. The result also feeds the guard.
        result_r is the result in R; the guard counts it as percent of capital at the 1 percent risk rule."""
        if not self.guard.can_practice():
            return {"ok": False, "why": self.guard.status()["text"]}
        res = self.tracker.add_practice(symbol, side, entry, stop, target, result_r, mistake, note, confirm=confirm)
        if res.get("ok"):
            self.guard.record(float(result_r) * MAX_RISK_PCT, bool(mistake))
            res["guard"] = self.guard.status()
            self.save()
        return res
