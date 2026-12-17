# -*- coding: utf-8 -*-
"""alerts_local.py - price alerts that only NOTIFY. They never place, change or cancel an order.

Rules: "price_above" and "price_below" on one symbol. A rule fires when the LIVE price crosses the level. The caller
passes a price only while the feed is live and fresh (otherwise nothing is checked: no alert on stale data).
One-shot by default (the rule switches itself off after it fires). A repeating rule waits REPEAT_GAP seconds between
alerts. Bounded storage: at most MAX_RULES rules and MAX_EVENTS fired events, kept in one small json file written
atomically. No key, no network.
"""
import json
import math
import os
import time
import uuid
from typing import Dict, List

NOTIFY_ONLY = True                  # an alert is a message; it can never become an order
KINDS = {"price_above": "Price goes above", "price_below": "Price goes below"}
MAX_RULES = 50
MAX_EVENTS = 100
REPEAT_GAP = 600.0                  # seconds between two alerts of one repeating rule


class AlertBook:
    def __init__(self, path: str = ""):
        self.path = path
        self.rules: List[Dict] = []
        self.events: List[Dict] = []
        self.last_error = ""
        self.load()

    # ---- storage ----
    def load(self) -> None:
        if not self.path or not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError) as exc:
            self.last_error = "alerts file not read: %s" % str(exc)[:60]
            return
        if not isinstance(d, dict):
            return
        rules = d.get("rules") if isinstance(d.get("rules"), list) else []
        events = d.get("events") if isinstance(d.get("events"), list) else []
        self.rules = [r for r in rules if isinstance(r, dict) and r.get("kind") in KINDS][:MAX_RULES]
        self.events = [e for e in events if isinstance(e, dict)][:MAX_EVENTS]

    def save(self) -> bool:
        if not self.path:
            return False
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"rules": self.rules, "events": self.events}, fh)
            os.replace(tmp, self.path)
            self.last_error = ""
            return True
        except OSError as exc:
            self.last_error = "alerts file not saved: %s" % str(exc)[:60]
            return False

    # ---- rules ----
    def add(self, symbol: str, kind: str, value, repeat: bool = False) -> Dict:
        """Adds a rule. Returns a dict with "ok" True and the "rule", or "ok" False and a "reason" text."""
        sym = str(symbol or "").strip().upper()[:24]
        if not sym:
            return {"ok": False, "reason": "No symbol."}
        if kind not in KINDS:
            return {"ok": False, "reason": "Unknown alert kind."}
        try:
            val = float(value)
        except (TypeError, ValueError):
            return {"ok": False, "reason": "Type the price level as a number."}
        if not math.isfinite(val) or val <= 0:
            return {"ok": False, "reason": "The price level must be a positive number."}
        if len([r for r in self.rules if r.get("active")]) >= MAX_RULES:
            return {"ok": False, "reason": "Too many alerts (%d). Remove one first." % MAX_RULES}
        rule = {"id": uuid.uuid4().hex[:10], "symbol": sym, "kind": kind, "value": val, "repeat": bool(repeat),
                "active": True, "created": time.time(), "last_fired": 0.0}
        self.rules.append(rule)
        self.save()
        return {"ok": True, "rule": rule}

    def remove(self, rule_id: str) -> None:
        self.rules = [r for r in self.rules if r.get("id") != rule_id]
        self.save()

    def clear_events(self) -> None:
        self.events = []
        self.save()

    def describe(self, rule: Dict) -> str:
        return "%s %s %s%s" % (rule["symbol"], KINDS.get(rule["kind"], rule["kind"]).lower(), _fmt(rule["value"]),
                               "  (repeats)" if rule.get("repeat") else "")

    # ---- checking ----
    def check(self, symbol: str, price, now: float = 0.0) -> List[Dict]:
        """Call with the live price of `symbol`. Returns the events that fired (each has a "message")."""
        fired: List[Dict] = []
        try:
            px = float(price)
            if not math.isfinite(px) or px <= 0:
                return fired
        except (TypeError, ValueError):
            return fired
        t = now or time.time()
        sym = str(symbol or "").strip().upper()
        changed = False
        for r in self.rules:
            if not r.get("active") or r.get("symbol") != sym:
                continue
            hit = px >= r["value"] if r["kind"] == "price_above" else px <= r["value"]
            if not hit:
                continue
            if r.get("repeat") and t - float(r.get("last_fired") or 0.0) < REPEAT_GAP:
                continue
            r["last_fired"] = t
            if not r.get("repeat"):
                r["active"] = False
            word = "above" if r["kind"] == "price_above" else "below"
            ev = {"id": uuid.uuid4().hex[:10], "rule_id": r["id"], "symbol": sym, "kind": r["kind"], "time": t,
                  "message": "ALERT %s is %s %s (now %s). This is a message only. No order was placed."
                             % (sym, word, _fmt(r["value"]), _fmt(px))}
            self.events.insert(0, ev)
            fired.append(ev)
            changed = True
        if changed:
            self.events = self.events[:MAX_EVENTS]
            self.save()
        return fired


def _fmt(x) -> str:
    x = float(x)
    if abs(x) >= 1000:
        return "%.2f" % x
    if abs(x) >= 10:
        return "%.3f" % x
    return "%.5f" % x
