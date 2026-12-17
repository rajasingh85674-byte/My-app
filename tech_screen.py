# -*- coding: utf-8 -*-
"""tech_screen.py - the TECH tab: chart reading, trend, scanner score, headline rating and price alerts.

It reads only the LIVE candles of the symbol on the HUD. With no live data every card says NO LIVE DATA and nothing is
drawn or invented. It places no order and gives no advice. Everything on this tab is a description of the candles.

Cards (one column on a phone, two columns when the window is wide):
  1 status         LIVE or NO LIVE DATA, symbol, last refresh, REFRESH button
  2 chart          candles with order-block and gap zones, support and resistance lines, BOS / CHoCH / sweep marks
  3 trend          multi-timeframe table (1m, 3m, 5m, 15m, 1h) with score, confidence and an honest "conflicted" flag
  4 structure      premium / discount, last BOS and CHoCH, fresh zones with their invalidation rule, sweeps, levels
  5 scanner        condition-match score (NOT a profit prediction), matched and not-evaluated conditions
  6 headline       paste one headline: possible impact word rating by keyword rules (a reading of words, not a forecast)
  7 alerts         price above / below messages. An alert never places an order.
"""
import threading
import time
from datetime import datetime, timedelta, timezone

from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

import news_impact
from alerts_local import KINDS as ALERT_KINDS
from smc_engine import (CONDITION_TEXT, DISCLAIMER, MAX_BARS, analyze, fresh_zones, mtf_analyze, plain_trend,
                        scan_symbol)
from ui_hud import AutoLabel, Badge, BadgeRow, HudButton, HudFrame, P, esc, heading, vgrad

TWO_COLUMN_WIDTH = 700
IST = timezone(timedelta(hours=5, minutes=30))
NO_LIVE = "NO LIVE DATA"


def _p(x) -> str:
    """A price with a sensible number of decimals."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "-"
    if abs(x) >= 1000:
        return "%.2f" % x
    if abs(x) >= 10:
        return "%.3f" % x
    return "%.5f" % x


def _when(t) -> str:
    try:
        return datetime.fromtimestamp(float(t), IST).strftime("%d %b %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return "-"


# --------------------------------------------------------------------------- #
# chart with zones
# --------------------------------------------------------------------------- #
class ZoneChart(Widget):
    """Newest SHOWN candles with the zones found by smc_engine. Only real candles are drawn."""
    SHOWN = 70
    overlay = True                 # False = CLEAR: candles only, no zones, lines or marks

    def __init__(self, height=300, **kw):
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        self.height = dp(height)
        self.cs = []
        self.smc = None
        self.chip = NO_LIVE
        self.bind(pos=self._draw, size=self._draw)

    def update(self, cs, smc, chip, overlay=None):
        if overlay is not None:
            self.overlay = bool(overlay)
        self.cs = list(cs or [])
        self.smc = smc if smc and not smc.get("error") else None
        self.chip = str(chip or "")
        self._draw()

    def _text(self, text, x, y, color, size=9.0):
        try:
            lab = CoreLabel(text=str(text), font_size=sp(size))
            lab.refresh()
            tex = lab.texture
            Color(*color)
            Rectangle(texture=tex, pos=(x, y), size=tex.size)
            return tex.size
        except Exception:
            return (0, 0)

    def _draw(self, *_):
        self.canvas.clear()
        with self.canvas:
            Color(1, 1, 1, 1)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)], texture=vgrad(P["chart_top"], P["chart_bot"]))
            Color(*P["line"])
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(8)), width=1.0)
            shown = self.cs[-self.SHOWN:]
            live = len(shown) >= 2 and self.chip == "LIVE"
            chip_col = P["up"] if live else P["amber"]
            self._text(self.chip or NO_LIVE, self.x + dp(10), self.top - dp(20), chip_col, 9.5)
            if len(shown) < 2:
                return
            x0, x1 = self.x + dp(8), self.right - dp(62)
            y0, y1 = self.y + dp(10), self.top - dp(26)
            hi = max(c.h for c in shown)
            lo = min(c.l for c in shown)
            span = (hi - lo) or abs(hi) * 0.001 or 1.0
            lo, hi = lo - span * 0.06, hi + span * 0.06
            k = (y1 - y0) / (hi - lo)
            step = (x1 - x0) / len(shown)
            base = len(self.cs) - len(shown)

            def ypos(price):
                return y0 + (min(max(price, lo), hi) - lo) * k

            for g in range(1, 5):                                    # grid and price labels
                gy = y0 + (y1 - y0) * g / 5.0
                Color(P["line"][0], P["line"][1], P["line"][2], 0.45)
                Line(points=[x0, gy, x1, gy], width=1)
                self._text(_p(lo + (gy - y0) / k), x1 + dp(4), gy - dp(5), P["muted"], 8.5)

            smc = self.smc if self.overlay else None
            if smc:
                zones = [z for z in smc["order_blocks"] + smc["fvgs"] if z["status"] != "invalidated"]
                for z in zones:
                    if z["top"] < lo or z["bottom"] > hi:
                        continue
                    zx = x0 + max(z["origin_idx"] - base, 0) * step
                    col = P["up"] if z["direction"] == "bullish" else P["down"]
                    a = 0.20 if z["kind"] == "order_block" else 0.10
                    if z["status"] == "mitigated":
                        a *= 0.6
                    ya, yb = ypos(z["bottom"]), ypos(z["top"])
                    Color(col[0], col[1], col[2], a)
                    Rectangle(pos=(zx, ya), size=(x1 - zx, max(yb - ya, dp(1.5))))
                    Color(col[0], col[1], col[2], 0.55)
                    Line(rectangle=(zx, ya, x1 - zx, max(yb - ya, dp(1.5))), width=0.8)
                    self._text("OB" if z["kind"] == "order_block" else "FVG", zx + dp(2), yb - dp(10), col, 7.5)
                seen = set()
                for z in zones:                                        # invalidation lines (dashed): where the zone is wrong
                    ip = z.get("invalidation_price")
                    if ip is None or z["status"] != "fresh" or not (lo <= ip <= hi) or round(ip, 6) in seen:
                        continue
                    seen.add(round(ip, 6))
                    yy = ypos(ip)
                    Color(P["danger"][0], P["danger"][1], P["danger"][2], 0.8)
                    Line(points=[x0, yy, x1, yy], width=1, dash_length=dp(4), dash_offset=dp(3))
                    self._text("INV %s" % _p(ip), x1 - dp(70), yy + dp(1), P["danger"], 7.5)
                for lv in smc["levels"]:
                    if lo <= lv["price"] <= hi:
                        yy = ypos(lv["price"])
                        Color(P["amber"][0], P["amber"][1], P["amber"][2], 0.55)
                        Line(points=[x0, yy, x1, yy], width=1)
                        self._text("%s %s" % ("R" if lv["type"] == "resistance" else "S", _p(lv["price"])),
                                   x0 + dp(2), yy + dp(1), P["amber"], 7.5)

            for i, c in enumerate(shown):                              # candles
                cx = x0 + (i + 0.5) * step
                up = c.c >= c.o
                col = P["up"] if up else P["down"]
                Color(*col)
                Line(points=[cx, ypos(c.l), cx, ypos(c.h)], width=1)
                bw = max(dp(1.2), step * 0.62)
                yb, yt = ypos(min(c.o, c.c)), ypos(max(c.o, c.c))
                Rectangle(pos=(cx - bw / 2, yb), size=(bw, max(yt - yb, dp(1))))

            if smc:                                                    # structure marks
                for e in smc["structure_events"][-8:]:
                    i = e["idx"] - base
                    if 0 <= i < len(shown):
                        bull = e["direction"] == "bullish"
                        col = P["up"] if bull else P["down"]
                        cx = x0 + (i + 0.5) * step
                        yy = ypos(shown[i].l) - dp(11) if bull else ypos(shown[i].h) + dp(3)
                        self._text(e["type"], cx - dp(10), yy, col, 7.5)
                for s in smc["sweeps"][-4:]:
                    i = s["idx"] - base
                    if 0 <= i < len(shown):
                        cx = x0 + (i + 0.5) * step
                        up_side = s["side"] == "buy-side"
                        yy = ypos(shown[i].h) + dp(3) if up_side else ypos(shown[i].l) - dp(11)
                        self._text("SWEEP", cx - dp(11), yy, P["amber"], 7.0)
            last = shown[-1].c                                         # last price line
            ly = ypos(last)
            Color(P["a1"][0], P["a1"][1], P["a1"][2], 0.9)
            Line(points=[x0, ly, x1, ly], width=1)
            self._text(_p(last), x1 + dp(4), ly - dp(5), P["a1"], 8.5)


def chart_command(text):
    """Typed or spoken words for the chart overlay. Returns "draw", "clear" or "" (not a chart command).
    It only changes what is drawn. It never places, changes or cancels an order."""
    t = " ".join(str(text or "").lower().replace("-", " ").split())
    if not t or any(w in t for w in ("order", "buy", "sell", "trade", "close all")):
        return ""
    if any(p in t for p in ("clear chart", "clear levels", "clear the chart", "hide levels", "levels hatao", "levels clear",
                            "chart saaf", "chart clear", "levels saaf")):
        return "clear"
    if any(p in t for p in ("draw levels", "show levels", "draw zones", "show zones", "draw chart", "levels dikhao",
                            "levels lagao", "levels draw", "chart par levels", "zones dikhao")):
        return "draw"
    return ""


# --------------------------------------------------------------------------- #
# the tab
# --------------------------------------------------------------------------- #
class TechScreen:
    """get_state() returns {"symbol", "candles", "problem", "live"}; problem is "" only when the feed is live and fresh."""

    def __init__(self, app_status, get_state, alerts):
        self.say = app_status
        self.get_state = get_state
        self.alerts = alerts
        self.root = None
        self.grid = None
        self.cards = []
        self.busy = False
        self._key = None
        self.chart = None
        self.in_headline = None
        self.in_alert_value = None
        self.sp_alert = None
        self.repeat_on = False
        self.rules_box = None
        self.last = {"smc": None, "mtf": None, "scan": None, "cs": []}

    # ---- helpers ----
    def _label(self, text="", size=12, color=None):
        return AutoLabel(text=text, font_size=sp(size), color=color or P["text"])

    def _card(self, title, accent=None):
        card = HudFrame(accent=accent or P["a1"], padding=dp(10))
        card.add_widget(heading(title, accent))
        self.cards.append(card)
        return card

    def _btn(self, text, cb, accent=None, filled=False, height=44):
        b = HudButton(text=text, accent=accent or P["a1"], filled=filled, height=height)
        b.bind(on_release=lambda inst: cb())
        return b

    def _ti(self, hint, numeric=False, multiline=False, height=42):
        ti = TextInput(text="", hint_text=hint, multiline=multiline, font_size=sp(13), size_hint_y=None,
                       height=dp(height), background_color=P["panel"], foreground_color=P["text"],
                       hint_text_color=P["muted"], cursor_color=P["a1"], padding=(dp(8), dp(11)))
        if numeric:
            ti.input_filter = "float"
        return ti

    # ---- build ----
    def build(self):
        self.root = ScrollView(do_scroll_x=False, bar_width=dp(3))
        outer = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8), padding=(0, dp(4)))
        outer.bind(minimum_height=outer.setter("height"))
        self.root.add_widget(outer)

        top = self._card("TECHNICAL READING (chart structure, no advice)", P["a2"])
        top.add_widget(self._label("Reads the live candles of the HUD symbol. It describes what the chart did. It is "
                                   "not a signal, gives no buy or sell advice, and cannot promise any result.", 11, P["muted"]))
        br = BadgeRow()
        self.badge_live = Badge(NO_LIVE, "amber", icon="lock")
        br.add_widget(self.badge_live)
        br.add_widget(Badge("NO ORDER HERE", "blue"))
        top.add_widget(br)
        self.lbl_status = self._label("", 12)
        top.add_widget(self.lbl_status)
        top.add_widget(self._btn("REFRESH ANALYSIS", lambda: self.refresh(force=True), P["a1"], True))
        outer.add_widget(top)

        chart_card = self._card("CHART WITH ZONES", P["a1"])
        self.chart = ZoneChart(height=300)
        chart_card.add_widget(self.chart)
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(6))
        row.add_widget(self._btn("DRAW LEVELS", lambda: self.set_overlay(True), P["a1"], True))
        row.add_widget(self._btn("CLEAR", lambda: self.set_overlay(False), P["a2"]))
        chart_card.add_widget(row)
        chart_card.add_widget(self._label("Green box = bullish order block or gap, red box = bearish. Amber line = support "
                                          "or resistance from repeated swings. BOS = break of structure, CHoCH = change "
                                          "of character. Red dashed line INV = the level where that zone is wrong (an "
                                          "invalidation level, not an order). You can also type or say: draw levels / "
                                          "clear chart.", 10, P["muted"]))
        outer.add_widget(chart_card)

        self.grid = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        outer.add_widget(self.grid)
        for builder in (self._card_trend, self._card_structure, self._card_scan, self._card_headline, self._card_alerts):
            self.grid.add_widget(builder())
        Window.bind(width=lambda inst, w: self._columns())
        self._columns()
        self.refresh()
        return self.root

    def set_overlay(self, on):
        """DRAW LEVELS or CLEAR. Only changes what is drawn. It never touches an order."""
        self.chart.overlay = bool(on)
        self.chart._draw()
        self.say("Chart levels drawn." if on else "Chart cleared: candles only.")

    def _columns(self):
        if self.grid is not None:
            self.grid.cols = 2 if Window.width >= dp(TWO_COLUMN_WIDTH) else 1

    def _card_trend(self):
        c = self._card("TREND ON EACH TIMEFRAME", P["a1"])
        self.lbl_trend = self._label("", 12)
        c.add_widget(self.lbl_trend)
        c.add_widget(self._label("Score = 0.5 structure + 0.3 EMA20/EMA50 + 0.2 RSI. A higher timeframe weighs more. If "
                                 "timeframes disagree the result says conflicted and is never called strong.", 10, P["muted"]))
        return c

    def _card_structure(self):
        c = self._card("STRUCTURE, ZONES AND LEVELS", P["a2"])
        self.lbl_struct = self._label("", 12)
        c.add_widget(self.lbl_struct)
        return c

    def _card_scan(self):
        c = self._card("SCANNER (condition match)", P["a1"])
        self.lbl_scan = self._label("", 12)
        c.add_widget(self.lbl_scan)
        return c

    def _card_headline(self):
        c = self._card("HEADLINE RATING (words only)", P["a2"])
        c.add_widget(self._label("Paste one news headline. The rating is a keyword reading of the words. It does not "
                                 "predict the price, and the market can move the other way.", 10, P["muted"]))
        self.in_headline = self._ti("paste a headline here", multiline=True, height=70)
        c.add_widget(self.in_headline)
        c.add_widget(self._btn("RATE HEADLINE", self.rate_headline, P["a1"]))
        self.lbl_news = self._label("", 12)
        c.add_widget(self.lbl_news)
        return c

    def _card_alerts(self):
        c = self._card("PRICE ALERTS (message only)", P["a1"])
        c.add_widget(self._label("An alert shows a message when the live price crosses your level. It never places, "
                                 "changes or cancels an order. No alert fires on stale data.", 10, P["muted"]))
        labels = list(ALERT_KINDS.values())
        self.sp_alert = Spinner(text=labels[0], values=labels, size_hint_y=None, height=dp(42), font_size=sp(12),
                                background_normal="", background_color=P["panel"], color=P["text"])
        c.add_widget(self.sp_alert)
        self.in_alert_value = self._ti("price level", numeric=True)
        c.add_widget(self.in_alert_value)
        self.btn_repeat = self._btn("REPEAT: OFF", self.toggle_repeat, P["a2"], False, 40)
        c.add_widget(self.btn_repeat)
        c.add_widget(self._btn("ADD ALERT for the HUD symbol", self.add_alert, P["a1"], True))
        self.rules_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self.rules_box.bind(minimum_height=self.rules_box.setter("height"))
        c.add_widget(self.rules_box)
        self.lbl_events = self._label("", 11, P["muted"])
        c.add_widget(self.lbl_events)
        return c

    # ---- analysis ----
    def refresh(self, force=False):
        """Recomputes in a worker thread when the candles changed (or when forced), then redraws."""
        try:
            st = self.get_state()
        except Exception as exc:
            self.say("TECH: state not read: %s" % str(exc)[:60])
            return
        self._render_alerts()
        problem = st.get("problem") or ""
        cs = list(st.get("candles") or [])[-MAX_BARS:]
        if problem or len(cs) < 2:
            self._key = None
            self._show_no_data(problem or "%s: no candles yet." % NO_LIVE, st.get("symbol", ""))
            return
        key = (st.get("symbol"), len(cs), cs[-1].t, cs[-1].c)
        if self.busy or (key == self._key and not force):
            return
        self.busy = True
        self.lbl_status.text = esc("Reading %s now" % st.get("symbol", ""))
        threading.Thread(target=self._work, args=(st.get("symbol", ""), cs, key), daemon=True).start()

    def _work(self, symbol, cs, key):
        try:
            smc = analyze(cs, symbol=symbol)
            mtf = mtf_analyze(cs)
            scan = scan_symbol(cs, mtf)
            Clock.schedule_once(lambda dt: self._render(symbol, cs, key, smc, mtf, scan), 0)
        except Exception as exc:
            msg = str(exc)[:80]
            Clock.schedule_once(lambda dt: self._failed(msg), 0)

    def _failed(self, msg):
        self.busy = False
        self.lbl_status.text = esc("Analysis failed: %s" % msg)

    def _show_no_data(self, text, symbol):
        self.badge_live.set(NO_LIVE, "amber", "lock")
        self.lbl_status.text = esc(text)
        self.chart.update([], None, NO_LIVE)
        for lbl in (self.lbl_trend, self.lbl_struct, self.lbl_scan):
            lbl.text = esc("%s. Nothing is shown and nothing is invented." % NO_LIVE)

    def _render(self, symbol, cs, key, smc, mtf, scan):
        self.busy = False
        self._key = key
        self.last = {"smc": smc, "mtf": mtf, "scan": scan, "cs": cs}
        self.badge_live.set("LIVE", "green", "lock")
        self.lbl_status.text = esc("%s | %d candles read | updated %s IST" % (symbol, len(cs), _when(time.time())))
        self.chart.update(cs, smc, "LIVE")
        self.chart.update(cs, smc, "LIVE", overlay=self.chart.overlay)
        self.lbl_trend.text = esc(self.trend_text(mtf))
        self.lbl_struct.text = esc(self.structure_text(smc))
        self.lbl_scan.text = esc(self.scan_text(scan))

    # ---- texts (pure: used by the tests too) ----
    @staticmethod
    def trend_text(mtf):
        lines = []
        for v in mtf["timeframes"]:
            if not v.get("available"):
                lines.append("%s: not available (%s)" % (v["name"], v.get("reason", "")))
                continue
            ev = v.get("last_event")
            lines.append("%s: %s | score %+.2f | confidence %d%% | RSI %.0f | last %s" % (
                v["name"], v["direction"], v["score"], v["confidence"], v["rsi14"],
                ("%s %s" % (ev["type"], ev["direction"])) if ev else "no break yet"))
        c = mtf["combined"]
        st = mtf.get("state")
        if st:
            lines.append("")
            lines.append("Market state: %s. %s" % (st["state"], st["text"]))
        lines.append("")
        lines.append("Combined: %s" % plain_trend(c["status"]))
        lines.append(c["explanation"])
        if c.get("missing_timeframes"):
            lines.append("Not enough candles yet for: %s." % ", ".join(c["missing_timeframes"]))
        return "\n".join(lines)

    @staticmethod
    def structure_text(smc):
        if not smc or smc.get("error"):
            return "Not enough candles to read the structure (%s)." % ((smc or {}).get("error", "no data"))
        lines = ["Structure trend: %s" % smc["trend"]]
        pdz = smc.get("premium_discount")
        if pdz:
            where = ("Price is %s the last swing range" % pdz["zone"][pdz["zone"].index("(") + 1:-1]
                     if pdz["zone"].startswith("outside") else "Price is in the %s half" % pdz["zone"])
            lines.append("Range %s to %s. %s (%.0f%% of the range)." % (
                _p(pdz["range_low"]), _p(pdz["range_high"]), where, pdz["position_pct"]))
        for e in smc["structure_events"][-3:]:
            vol = "" if e["volume_ratio"] is None else ", volume x%.1f" % e["volume_ratio"]
            lines.append("%s %s at %s (%s%s)" % (e["type"], e["direction"], _p(e["level"]), _when(e["time"]), vol))
        zs = fresh_zones(smc, 4)
        if zs:
            lines.append("")
            lines.append("Fresh zones (nearest first):")
            for z in zs:
                name = "order block" if z["kind"] == "order_block" else "fair value gap"
                dist = "price inside" if z.get("price_inside") else "%.2f ATR away" % abs(z.get("distance_atr") or 0)
                lines.append("- %s %s %s to %s, %s. Invalid if: %s" % (z["direction"], name, _p(z["bottom"]), _p(z["top"]),
                                                                       dist, z["invalidation"]))
        if smc["sweeps"]:
            s = smc["sweeps"][-1]
            lines.append("")
            lines.append("Last sweep: %s (%s)" % (s["description"], _when(s["time"])))
        if smc["levels"]:
            lines.append("")
            lines.append("Levels: " + ", ".join("%s %s (%d touches)" % (
                "R" if lv["type"] == "resistance" else "S", _p(lv["price"]), lv["touches"]) for lv in smc["levels"]))
        lines.append("")
        lines.append(DISCLAIMER)
        return "\n".join(lines)

    @staticmethod
    def scan_text(scan):
        if not scan or scan.get("score") is None:
            return "Scanner: %s" % ((scan or {}).get("error") or "no condition could be evaluated.")
        lines = ["Condition match: %d of 100" % scan["score"], scan["note"]]
        if scan["reasons"]:
            lines.append("")
            lines.append("True now:")
            for r in scan["reasons"]:
                lines.append("- %s: %s" % (CONDITION_TEXT.get(r["condition"], r["condition"]), r["detail"]))
        else:
            lines.append("None of the evaluated conditions is true now.")
        if scan["not_evaluated"]:
            lines.append("")
            lines.append("Not evaluated:")
            for r in scan["not_evaluated"]:
                lines.append("- %s: %s" % (CONDITION_TEXT.get(r["condition"], r["condition"]), r["reason"]))
        return "\n".join(lines)

    # ---- headline ----
    def rate_headline(self):
        text = (self.in_headline.text or "").strip()
        if not text:
            self.lbl_news.text = esc("Paste a headline first.")
            return
        r = news_impact.rate(text[:400])
        self.lbl_news.text = esc(self.headline_text(r))

    @staticmethod
    def headline_text(r):
        return ("Words read as: %s (%s), score %+d.\nBecause: %s.\n%s\nThis reads the words only. It is not a forecast "
                "and not advice." % (r["impact"], r["impact_hi"], r["impact_score"], "; ".join(r["reasons"]),
                                     "Routine filing: usually no price meaning." if r["routine"] else
                                     "Market-wide headline: weak link to this stock." if r["market_wide"] else ""))

    # ---- alerts ----
    def toggle_repeat(self):
        self.repeat_on = not self.repeat_on
        self.btn_repeat.text = "REPEAT: %s" % ("ON (every 10 min at most)" if self.repeat_on else "OFF")

    def add_alert(self):
        try:
            symbol = self.get_state().get("symbol", "")
        except Exception:
            symbol = ""
        kind = next((k for k, v in ALERT_KINDS.items() if v == self.sp_alert.text), "price_above")
        res = self.alerts.add(symbol, kind, self.in_alert_value.text, self.repeat_on)
        if res["ok"]:
            self.in_alert_value.text = ""
            self.say("Alert added. It is a message only.")
        else:
            self.say(res["reason"])
        self._render_alerts()

    def remove_alert(self, rule_id):
        self.alerts.remove(rule_id)
        self._render_alerts()

    def _render_alerts(self):
        if self.rules_box is None:
            return
        self.rules_box.clear_widgets()
        active = [r for r in self.alerts.rules if r.get("active")]
        if not active:
            self.rules_box.add_widget(self._label("No active alert.", 11, P["muted"]))
        for r in active:
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(6))
            row.add_widget(self._label(esc(self.alerts.describe(r)), 12))
            b = HudButton(text="X", accent=P["danger"], height=36)
            b.size_hint_x = None
            b.width = dp(46)
            b.bind(on_release=lambda inst, rid=r["id"]: self.remove_alert(rid))
            row.add_widget(b)
            self.rules_box.add_widget(row)
        ev = self.alerts.events[:4]
        self.lbl_events.text = esc("Fired: " + " | ".join("%s %s" % (_when(e["time"]), e["message"][:60]) for e in ev)) if ev else ""
