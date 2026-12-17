"""ui_cards.py - trading-platform widgets of Tactical Neural Matrix (NEON v2 look).

  MarketCard      one ATM-style card for ONE market: its own mini chart, price, change, signal and glow.
                  GREEN edge and arrow when the market is up, RED when it is down. Tap = detail pop-up.
  MarketGrid      cards in a grid that picks the number of columns from the width (fits any screen size).
  RankList        a list of markets (STRONG momentum list, or WEAK / HIGH RISK list), one tappable row each.
  OrderTicket     the order / invest ticket. It only REVIEWS: the real order still needs the CONFIRM button.
  AddMarketBox    type a market name, ADD, and remove the ones you added.
  open_market_popup  the full detail of one market.

No icon fonts: every symbol is drawn with vectors. No data is invented: without candles a card says NO LIVE DATA.
"""
import math
import zlib

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle, Triangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from market_board import NO_LIVE_DATA, RISKY, STRONG, detail_text
from ui_hud import ANIM, P, AutoLabel, HudButton, HudChart, HudFrame, esc, heading, hud_popup, rgba_of, vgrad

GREEN_HEX, RED_HEX, AMBER_HEX, MUTED_HEX = "#00e676", "#ff5252", "#ffb300", "#8fa4bb"


def _tone(signal):
    """(hex colour, rgba) for GREEN / RED / anything else."""
    hx = GREEN_HEX if signal == "GREEN" else RED_HEX if signal == "RED" else MUTED_HEX
    return hx, rgba_of(hx)


def _draw_text(text, x, y, size, color, bold=True, max_w=None, align="left"):
    """Draws one line of text with its left-bottom corner at (x, y). Returns the width drawn. Never raises."""
    try:
        lab = CoreLabel(text=str(text), font_size=size, bold=bold)
        lab.refresh()
        tex = lab.texture
        if tex is None:
            return 0
        w, h = tex.size
        scale = 1.0
        if max_w and w > max_w:
            scale = max_w / float(w)
        dw, dh = w * scale, h * scale
        px = x if align == "left" else x - dw if align == "right" else x - dw / 2.0
        Color(color[0], color[1], color[2], color[3] if len(color) > 3 else 1)
        Rectangle(texture=tex, size=(dw, dh), pos=(px, y))
        return dw
    except Exception:
        return 0


# --------------------------------------------------------------------------- #
# one market card
# --------------------------------------------------------------------------- #
class MarketCard(ButtonBehavior, Widget):
    """ATM-style card: a rounded body, a dark screen with the mini chart, the signal strip under it."""

    def __init__(self, symbol, **kw):
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        self.height = dp(150)
        self.symbol = symbol
        self.rep = None
        self.candles = []
        self.seed = (zlib.crc32(symbol.encode("utf-8")) % 628) / 100.0       # every card pulses at its own moment
        self._tick = -1
        self.selected = False
        self.bind(pos=self._draw, size=self._draw, state=self._draw)
        ANIM.register(self)

    def set_data(self, rep, candles):
        self.rep = rep
        self.candles = list(candles or [])[-30:]
        self._draw()

    def on_phase(self, phase):
        t = int(phase * 3)
        if t != self._tick and self.rep is not None and self.rep.get("live"):
            self._tick = t
            self._draw_glow()                      # only the glow lines pulse; text and chart are not redrawn

    def _glow(self):
        phase = ANIM.phase if ANIM.enabled else 0.0
        return 0.5 + 0.5 * math.sin(phase * 2.0 + self.seed)

    def _draw_glow(self):
        self.canvas.before.clear()
        x, y, w, h = self.x, self.y, self.width, self.height
        rep = self.rep or {"live": False, "signal": "NONE"}
        _hx, col = _tone(rep.get("signal"))
        pulse = self._glow() if rep.get("live") else 0.0
        with self.canvas.before:
            Color(col[0], col[1], col[2], 0.07 + 0.10 * pulse)                       # wide glow, unique per card
            Line(rounded_rectangle=(x - dp(2), y - dp(2), w + dp(4), h + dp(4), dp(12)), width=dp(4.5))
            Color(col[0], col[1], col[2], 0.22 + 0.16 * pulse)
            Line(rounded_rectangle=(x - dp(1), y - dp(1), w + dp(2), h + dp(2), dp(10)), width=dp(2.2))

    def _draw(self, *_):
        self._draw_glow()
        self.canvas.clear()
        x, y, w, h = self.x, self.y, self.width, self.height
        rep = self.rep or {"live": False, "signal": "NONE", "symbol": self.symbol}
        hx, col = _tone(rep.get("signal"))
        down = self.state == "down"
        with self.canvas:
            Color(1, 1, 1, 1)
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(9)],
                             texture=vgrad(rgba_of("#14243a" if down else "#0f1d30"), rgba_of("#08111d")))
            Color(col[0], col[1], col[2], 1.0)
            Line(rounded_rectangle=(x, y, w, h, dp(9)), width=1.6 if not self.selected else 2.4)
            Color(col[0], col[1], col[2], 0.28)
            Line(rounded_rectangle=(x + dp(3), y + dp(3), w - dp(6), h - dp(6), dp(7)), width=1)
            pad = dp(10)
            # top line: symbol and the rating
            _draw_text(self.symbol, x + pad, y + h - dp(24), sp(14), rgba_of("#e7f0fb"), True, w * 0.55)
            tag = rep.get("class", "") if rep.get("live") else ""
            if tag:
                tcol = rgba_of(GREEN_HEX if tag == STRONG else AMBER_HEX if tag != RISKY else RED_HEX)
                _draw_text(tag, x + w - pad, y + h - dp(22), sp(9), tcol, True, w * 0.4, "right")
            # the screen
            sx, sy, sw, sh = x + pad, y + dp(44), w - 2 * pad, h - dp(76)
            Color(*rgba_of("#050c16"))
            RoundedRectangle(pos=(sx, sy), size=(sw, sh), radius=[dp(5)])
            Color(col[0], col[1], col[2], 0.35)
            Line(rounded_rectangle=(sx, sy, sw, sh, dp(5)), width=1)
            if rep.get("live") and len(self.candles) >= 2:
                self._mini_chart(sx + dp(4), sy + dp(4), sw - dp(8), sh - dp(8))
                _draw_text("%.2f" % rep["price"], sx + dp(6), sy + sh - dp(18), sp(12), rgba_of("#e7f0fb"), True,
                           sw * 0.6)
                _draw_text("%+.2f%%" % rep["pct"], sx + sw - dp(6), sy + sh - dp(18), sp(12), col, True, sw * 0.4,
                           "right")
            else:
                _draw_text(NO_LIVE_DATA, sx + sw / 2.0, sy + sh / 2.0 - dp(6), sp(11), rgba_of(AMBER_HEX), True,
                           sw - dp(8), "center")
            # signal strip: arrow + word + motion
            ay = y + dp(22)
            ax = x + pad + dp(8)
            Color(col[0], col[1], col[2], 1)
            if rep.get("signal") == "GREEN":
                Triangle(points=[ax - dp(7), ay - dp(5), ax + dp(7), ay - dp(5), ax, ay + dp(7)])
            elif rep.get("signal") == "RED":
                Triangle(points=[ax - dp(7), ay + dp(5), ax + dp(7), ay + dp(5), ax, ay - dp(7)])
            else:
                Line(points=[ax - dp(7), ay, ax + dp(7), ay], width=1.6)
            word = "BULLISH" if rep.get("signal") == "GREEN" else "BEARISH" if rep.get("signal") == "RED" else "NO DATA"
            _draw_text(word, ax + dp(14), ay - dp(7), sp(11), col, True, w * 0.4)
            if rep.get("live"):
                _draw_text(rep["motion"], x + pad, y + dp(6), sp(9), rgba_of("#b7c7da"), False, w - 2 * pad)

    def _mini_chart(self, x, y, w, h):
        data = self.candles
        hi = max(c.h for c in data)
        lo = min(c.l for c in data)
        span = (hi - lo) or 1.0
        n = len(data)
        slot = w / float(n)
        body = max(dp(1.5), slot * 0.62)
        top = h * 0.70                                     # the price text sits in the top 30 percent
        for i, c in enumerate(data):
            cx = x + slot * (i + 0.5)
            up = c.c >= c.o
            Color(*rgba_of(GREEN_HEX if up else RED_HEX))
            y_hi = y + (c.h - lo) / span * top
            y_lo = y + (c.l - lo) / span * top
            y_o = y + (c.o - lo) / span * top
            y_c = y + (c.c - lo) / span * top
            Line(points=[cx, y_lo, cx, y_hi], width=1)
            Rectangle(pos=(cx - body / 2.0, min(y_o, y_c)), size=(body, max(dp(1), abs(y_c - y_o))))


class MarketGrid(GridLayout):
    """Cards in as many columns as fit: one column on a narrow phone, more on a wide screen or tablet."""
    MIN_CARD = 170

    def __init__(self, on_open=None, **kw):
        kw.setdefault("cols", 2)
        kw.setdefault("spacing", dp(10))
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        self.on_open = on_open
        self.cards = {}
        self.row_default_height = dp(150)
        self.row_force_default = True
        self.bind(minimum_height=self.setter("height"), width=self._cols)

    def _cols(self, *_):
        self.cols = max(1, int(self.width // dp(self.MIN_CARD)))

    def set_cards(self, items):
        """items: list of (symbol, report, candles). Rebuilds the cards, one per market."""
        self.clear_widgets()
        self.cards = {}
        for symbol, rep, candles in items:
            card = MarketCard(symbol)
            card.set_data(rep, candles)
            card.bind(on_release=lambda inst, s=symbol: self.on_open(s) if self.on_open else None)
            self.cards[symbol] = card
            self.add_widget(card)
        self._cols()

    def mark(self, symbol):
        for s, c in self.cards.items():
            c.selected = (s == symbol)
            c._draw()


# --------------------------------------------------------------------------- #
# strong / weak lists
# --------------------------------------------------------------------------- #
class RankList(HudFrame):
    """One list of markets. Each row says in plain words how the market moves."""

    def __init__(self, title, accent, empty_text, on_tap=None, **kw):
        super().__init__(accent=accent, **kw)
        self.on_tap = on_tap
        self.empty_text = empty_text
        self.add_widget(heading(title, accent))
        self.rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.rows.bind(minimum_height=self.rows.setter("height"))
        self.add_widget(self.rows)
        self.set_rows([])

    def set_rows(self, reps):
        self.rows.clear_widgets()
        if not reps:
            self.rows.add_widget(AutoLabel(text=esc(self.empty_text), font_size=sp(12), color=P["muted"]))
            return
        for r in reps:
            green = r["signal"] == "GREEN"
            risk = ("  |  RISK: " + r["tags"][0]) if r["class"] != STRONG and r["tags"] else ""
            b = HudButton(text="%s   %+.2f%%   momentum %.0f/100\n%s%s" % (r["symbol"], r["pct"], r["score"],
                                                                            r["motion"], risk),
                          accent=P["up"] if green else P["down"], filled=(r["class"] == STRONG), height=62)
            b.bind(on_release=lambda inst, s=r["symbol"]: self.on_tap(s) if self.on_tap else None)
            self.rows.add_widget(b)


# --------------------------------------------------------------------------- #
# order / invest ticket
# --------------------------------------------------------------------------- #
class OrderTicket(HudFrame):
    """Order ticket that works at any size: every row is a relative layout and all text wraps.
    It never sends anything. REVIEW ORDER opens the CONFIRM pop-up of the app; only CONFIRM places the order."""
    RISKS = (0.25, 0.5, 1.0)

    def __init__(self, on_review=None, **kw):
        super().__init__(accent=P["a2"], **kw)
        self.on_review = on_review
        self.side = "BUY"
        self.risk = 1.0
        self.add_widget(heading("ORDER TICKET", P["a2"]))
        self.lbl_head = AutoLabel(text="NO LIVE DATA", font_size=sp(13))
        self.add_widget(self.lbl_head)
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8))
        self.b_buy = HudButton(text="BUY", accent=P["up"], filled=True, height=48)
        self.b_sell = HudButton(text="SELL", accent=P["down"], height=48)
        self.b_buy.bind(on_release=lambda inst: self.set_side("BUY"))
        self.b_sell.bind(on_release=lambda inst: self.set_side("SELL"))
        row.add_widget(self.b_buy)
        row.add_widget(self.b_sell)
        self.add_widget(row)
        self.add_widget(AutoLabel(text="Risk per trade (never more than 1%)", font_size=sp(11), color=P["muted"]))
        rrow = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(6))
        self.risk_btns = {}
        for r in self.RISKS:
            b = HudButton(text="%g%%" % r, accent=P["a1"], filled=(r == self.risk), height=40)
            b.bind(on_release=lambda inst, v=r: self.set_risk(v))
            self.risk_btns[r] = b
            rrow.add_widget(b)
        self.add_widget(rrow)
        self.lbl_nums = AutoLabel(text="", font_size=sp(12))
        self.add_widget(self.lbl_nums)
        self.lbl_conn = AutoLabel(text="", font_size=sp(11), color=P["muted"])
        self.add_widget(self.lbl_conn)
        self.btn_review = HudButton(text="REVIEW ORDER", accent=P["a2"], filled=True, height=52)
        self.btn_review.bind(on_release=lambda inst: self._review())
        self.add_widget(self.btn_review)
        self.add_widget(AutoLabel(text="REVIEW only opens the CONFIRM window. No order leaves the app without CONFIRM.",
                                  font_size=sp(10), color=P["muted"]))

    def set_side(self, side):
        self.side = "SELL" if side == "SELL" else "BUY"
        self.b_buy.set_accent(P["up"], filled=(self.side == "BUY"))
        self.b_sell.set_accent(P["down"], filled=(self.side == "SELL"))

    def set_risk(self, pct):
        self.risk = min(1.0, max(0.01, float(pct)))
        for r, b in self.risk_btns.items():
            b.set_accent(P["a1"], filled=(r == pct))

    def set_state(self, head, numbers, connector_text, enabled):
        self.lbl_head.text = head
        self.lbl_nums.text = numbers
        self.lbl_conn.text = connector_text
        self.btn_review.disabled = not enabled
        self.btn_review.opacity = 1.0 if enabled else 0.5

    def _review(self):
        if self.on_review:
            self.on_review(self.side, self.risk)


# --------------------------------------------------------------------------- #
# add markets
# --------------------------------------------------------------------------- #
class AddMarketBox(HudFrame):
    """A text box, an ADD button and one REMOVE chip for every market the user added."""

    def __init__(self, on_add=None, on_remove=None, **kw):
        super().__init__(accent=P["a1"], **kw)
        self.on_add, self.on_remove = on_add, on_remove
        self.add_widget(heading("MY MARKETS  |  ADD A NEW MARKET"))
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46), spacing=dp(8))
        self.inp = TextInput(multiline=False, hint_text="Market name, for example TATAMOTORS", font_size=sp(14),
                             background_color=rgba_of("#0a1626"), foreground_color=rgba_of("#e7f0fb"),
                             hint_text_color=rgba_of("#6f849b"), cursor_color=rgba_of("#00e5ff"),
                             padding=(dp(10), dp(12)), write_tab=False, input_type="text")
        self.inp.bind(on_text_validate=lambda inst: self._add())
        add = HudButton(text="ADD", accent=P["up"], filled=True, height=46, size_hint_x=None, width=dp(84))
        add.bind(on_release=lambda inst: self._add())
        row.add_widget(self.inp)
        row.add_widget(add)
        self.add_widget(row)
        self.lbl = AutoLabel(text="", font_size=sp(11), color=P["muted"])
        self.add_widget(self.lbl)
        self.chips = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self.chips.bind(minimum_height=self.chips.setter("height"))
        self.add_widget(self.chips)

    def _add(self):
        text = self.inp.text.strip()
        if text and self.on_add:
            self.on_add(text)
        self.inp.text = ""

    def message(self, text):
        self.lbl.text = esc(text)

    def set_items(self, items):
        self.chips.clear_widgets()
        for s in items:
            b = HudButton(text="REMOVE  %s" % s, accent=P["danger"], height=38)
            b.bind(on_release=lambda inst, sym=s: self.on_remove(sym) if self.on_remove else None)
            self.chips.add_widget(b)


# --------------------------------------------------------------------------- #
# detail pop-up
# --------------------------------------------------------------------------- #
def open_market_popup(rep, candles, on_hud=None, on_trade=None, extra=""):
    """Full detail of one market: chart, plain-word movement, risk warnings and two action buttons."""
    _hx, col = _tone(rep.get("signal"))
    content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
    chart = HudChart(height=190)
    if rep.get("live") and candles:
        chart.update(candles, [])
    content.add_widget(chart)
    content.add_widget(AutoLabel(text=esc(detail_text(rep) + (("\n\n" + extra) if extra else "")), font_size=sp(12)))
    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(50), spacing=dp(6))
    pop = hud_popup(title="%s  DETAIL" % rep.get("symbol", ""), content=content, size_hint=(0.95, None),
                    height=dp(640), separator_color=col)
    b1 = HudButton(text="OPEN ON HUD", accent=P["a1"], height=50)
    b2 = HudButton(text="ORDER TICKET", accent=P["up"] if rep.get("signal") != "RED" else P["down"], filled=True,
                   height=50)
    b3 = HudButton(text="CLOSE", accent=P["muted"], height=50)
    b1.bind(on_release=lambda inst: (pop.dismiss(), on_hud(rep["symbol"]) if on_hud else None))
    b2.bind(on_release=lambda inst: (pop.dismiss(), on_trade(rep["symbol"]) if on_trade else None))
    b3.bind(on_release=lambda inst: pop.dismiss())
    for b in (b1, b2, b3):
        row.add_widget(b)
    content.add_widget(row)
    pop.open()
    return pop
