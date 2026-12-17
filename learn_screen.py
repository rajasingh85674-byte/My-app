"""learn_screen.py - the LEARN tab: practice, rules check and notes. No live order, no key, no network.

LEARN -> ANALYZE -> VERIFY -> PRACTICE -> REVIEW -> IMPROVE

Cards (one column on a phone, two columns on a tablet or laptop):
  1 purpose and discipline guard (locks PRACTICE after 2 mistakes in a row or a 2 percent loss in a day; the user
    unlocks by hand on the next day)
  2 smart calculator (capital, entry, stop-loss, target -> size, loss, reward)
  3 learning dashboard (topics learned, today, next topic, practice history, performance)
  4 practice entry (always asks for the user's own CONFIRM)
  5 three-agent check (ANALYST, RISK, CHALLENGER)
  6 mistake journal
  7 chart and setup notes (any charting tool; the levels are only text the user types)
  8 checklists: setup, screener criteria, market time and news memory
  9 Book Knowledge and Pattern Scanner (offline guide and checklist): the user picks a book idea, a chart pattern or a
    candle, reads the Hindi guide and its invalidation rule, ticks the rules on HIS OWN chart, types his own prices and
    notes, and saves them to the practice journal after a CONFIRM. Nothing is detected for him and no data is read.
The screen only reads and writes learn_desk.LearnState. It places no order and shows no market data of its own.
"""
import os
from datetime import datetime, timedelta, timezone

from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from learn_desk import (BIASES, MAX_DAILY_LOSS_PCT, MAX_MISTAKES_IN_A_ROW, RULES, SCREENER_CRITERIA, SETUP_CHECKLIST,
                        MARKET_MEMORY, TIMEFRAMES, LearnState, calc, cross_check, market_phase)
from trading_knowledge import (NO_LIVE_DATA, TOPICS, book_groups, book_item, book_keys, book_rules, book_text,
                               book_title)
from ui_hud import AutoLabel, Badge, BadgeRow, HudButton, HudFrame, P, asset_path, esc, heading, hud_popup

TWO_COLUMN_WIDTH = 700                 # dp: tablets and laptops get two columns
IST = timezone(timedelta(hours=5, minutes=30))


def _ist_now():
    return datetime.now(timezone.utc).astimezone(IST)


FONT_FILES = ("NotoSansDevanagari-Regular.ttf", "NotoSansDevanagari.ttf", "Mukta-Regular.ttf", "Hind-Regular.ttf")
SYSTEM_FONTS = ("/system/fonts/NotoSansDevanagari-Regular.ttf", "/system/fonts/NotoSansDevanagariUI-Regular.ttf",
                "/system/fonts/Lohit-Devanagari.ttf", "/system/fonts/DroidSansDevanagari-Regular.ttf")
MAX_BOOK_RULES = 7


def hindi_font() -> str:
    """Path of a font that has Devanagari letters: the app's assets folder first, then the phone's own fonts.
    Returns "" when none is found (the Hindi text may then show as boxes; the English lines still work)."""
    for name in FONT_FILES:
        p = asset_path(name)
        if p:
            return p
    for p in SYSTEM_FONTS:
        try:
            if os.path.isfile(p):
                return p
        except OSError:
            continue
    return ""


def _show(widget, on, height=46):
    """Shows or hides a row without removing it."""
    widget.opacity = 1 if on else 0
    widget.disabled = not on
    widget.height = dp(height) if on else 0


class LearnScreen:
    """Builds the LEARN tab. app_status(msg) shows a short message; get_analysis() returns the chart analysis dict
    of the symbol on the HUD (or a NO LIVE DATA dict)."""

    def __init__(self, state: LearnState, app_status, get_analysis):
        self.state = state
        self.say = app_status
        self.get_analysis = get_analysis
        self.root = None
        self.grid = None
        self.cards = []
        self.in_calc = {}
        self.setup_buttons = []
        self.check_buttons = {"SCREENER": [], "MARKET": []}
        self.book_buttons = []
        self.book_key = ""
        self._titles = {}
        self.font_hi = hindi_font()

    # ------------------------------------------------------------------ #
    # small widget helpers
    # ------------------------------------------------------------------ #
    def _ti(self, hint, numeric=False, text="", multiline=False, height=42):
        ti = TextInput(text=text, hint_text=hint, multiline=multiline, font_size=sp(13), size_hint_y=None,
                       height=dp(height), background_color=P["panel"], foreground_color=P["text"],
                       hint_text_color=P["muted"], cursor_color=P["a1"], padding=(dp(8), dp(11)))
        if numeric:
            ti.input_filter = "float"
        return ti

    def _spin(self, values, current):
        sp_ = Spinner(text=current, values=list(values), size_hint_y=None, height=dp(42), font_size=sp(12),
                      background_normal="", background_color=P["panel"], color=P["text"])
        return sp_

    def _row(self, *widgets, height=42):
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(height), spacing=dp(6))
        for w in widgets:
            row.add_widget(w)
        return row

    def _btn(self, text, cb, accent=None, filled=False, height=44):
        b = HudButton(text=text, accent=accent or P["a1"], filled=filled, height=height)
        b.bind(on_release=lambda inst: cb())
        return b

    def _label(self, text="", size=12, color=None):
        return AutoLabel(text=text, font_size=sp(size), color=color or P["text"])

    def _card(self, title, accent=None):
        card = HudFrame(accent=accent or P["a1"], padding=dp(10))
        card.add_widget(heading(title, accent))
        self.cards.append(card)
        return card

    def _save(self):
        if not self.state.save():
            self.say("LEARN data not saved: %s" % (self.state.last_error or "unknown reason"))

    # ------------------------------------------------------------------ #
    # build
    # ------------------------------------------------------------------ #
    def build(self):
        self.root = ScrollView(do_scroll_x=False, bar_width=dp(3))
        outer = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8), padding=(0, dp(4)))
        outer.bind(minimum_height=outer.setter("height"))
        self.root.add_widget(outer)

        top = self._card("LEARN > ANALYZE > VERIFY > PRACTICE > REVIEW > IMPROVE", P["a2"])
        top.add_widget(self._label("PRACTICE ONLY. This tab has no real order, no live-data claim and no promise of "
                                   "profit. Slow and careful beats fast.", 11, P["muted"]))
        br = BadgeRow()
        self.badge_guard = Badge("PRACTICE OPEN", "green", icon="lock")
        br.add_widget(self.badge_guard)
        br.add_widget(Badge("NO REAL ORDER", "blue"))
        top.add_widget(br)
        self.lbl_guard = self._label("", 12)
        top.add_widget(self.lbl_guard)
        top.add_widget(self._btn("UNLOCK PRACTICE (next day only)", self.unlock, P["a1"]))
        outer.add_widget(top)

        self.grid = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        outer.add_widget(self.grid)
        for builder in (self._card_calc, self._card_dashboard, self._card_books, self._card_practice, self._card_agents,
                        self._card_journal, self._card_notes, self._card_lists):
            self.grid.add_widget(builder())
        Window.bind(width=lambda inst, w: self._columns())
        self._columns()
        self.refresh()
        return self.root

    def _columns(self):
        if self.grid is not None:
            self.grid.cols = 2 if Window.width >= dp(TWO_COLUMN_WIDTH) else 1

    # ------------------------------------------------------------------ #
    # 1 guard
    # ------------------------------------------------------------------ #
    def unlock(self):
        g = self.state.guard
        if not g.locked:
            self.say("Practice is already open.")
        elif g.unlock():
            self._save()
            self.say("Practice unlocked. Start with the checklist.")
        else:
            self.say("Locked today. Rest, review the journal, and unlock tomorrow.")
        self.refresh()

    # ------------------------------------------------------------------ #
    # 2 calculator
    # ------------------------------------------------------------------ #
    def _card_calc(self):
        c = self._card("SMART CALCULATOR", P["a1"])
        c.add_widget(self._label("Fill the four boxes. Size, loss and reward appear at once. Risk is fixed at 1 percent "
                                 "of capital at most.", 11, P["muted"]))
        for key, hint in (("capital", "capital"), ("entry", "entry price"), ("stop", "stop-loss price"),
                          ("target", "target price")):
            ti = self._ti(hint, numeric=True)
            ti.bind(text=lambda inst, v: self.recalc())
            self.in_calc[key] = ti
            c.add_widget(ti)
        self.lbl_calc = self._label("Waiting for the four numbers.", 12)
        c.add_widget(self.lbl_calc)
        return c

    def recalc(self):
        vals = [self.in_calc[k].text.strip() for k in ("capital", "entry", "stop", "target")]
        if not all(vals):
            self.lbl_calc.text = "Waiting for the four numbers."
            return
        self.lbl_calc.text = esc(calc(*vals)["text"])

    # ------------------------------------------------------------------ #
    # 3 dashboard
    # ------------------------------------------------------------------ #
    def _card_dashboard(self):
        c = self._card("LEARNING DASHBOARD", P["a2"])
        self.lbl_progress = self._label("", 12)
        c.add_widget(self.lbl_progress)
        names = [t[0] for t in TOPICS]
        self.sp_topic = self._spin(names, names[0])
        c.add_widget(self.sp_topic)
        c.add_widget(self._row(self._btn("READ TOPIC", self.read_topic, P["a2"]),
                               self._btn("MARK LEARNED", self.mark_topic, P["up"]), height=44))
        self.lbl_perf = self._label("", 12)
        c.add_widget(self.lbl_perf)
        self.lbl_hist = self._label("", 11, P["muted"])
        c.add_widget(self.lbl_hist)
        return c

    def read_topic(self):
        name = self.sp_topic.text
        text = dict((t[0], t[2]) for t in TOPICS).get(name, "")
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        sv = ScrollView(do_scroll_x=False)
        lbl = AutoLabel(text=esc(text), font_size=sp(13))
        sv.add_widget(lbl)
        box.add_widget(sv)
        pop = hud_popup(title=name, content=box, size_hint=(0.94, 0.8))
        close = HudButton(text="CLOSE", accent=P["a1"], height=44)
        close.bind(on_release=lambda inst: pop.dismiss())
        box.add_widget(close)
        pop.open()

    def mark_topic(self):
        name = self.sp_topic.text
        if self.state.tracker.mark_done(name):
            self._save()
            self.say("Topic learned: %s." % name)
        else:
            self.say("Already marked: %s." % name)
        self.refresh()

    # ------------------------------------------------------------------ #
    # 9 book knowledge and pattern scanner
    # ------------------------------------------------------------------ #
    def _label_hi(self, text="", size=13, color=None):
        lbl = self._label(text, size, color)
        if self.font_hi:
            lbl.font_name = self.font_hi
        return lbl

    def _card_books(self):
        c = self._card("BOOK KNOWLEDGE AND PATTERN SCANNER (offline guide and checklist)", P["a2"])
        c.add_widget(self._label("Pick a book idea, a chart pattern or a candle. Read the rules, tick them on YOUR own "
                                 "chart, type your own prices and notes, then save to the practice journal. Nothing is "
                                 "detected for you and no market data is read. A pattern is a tendency, not a promise.",
                                 11, P["muted"]))
        if not self.font_hi:
            c.add_widget(self._label("Hindi font not found. Put NotoSansDevanagari-Regular.ttf in the assets folder. "
                                     "Until then the Hindi text can show as boxes; the English line under each title "
                                     "still works.", 11, P["danger"]))
        groups = book_groups()
        self.sp_group = self._spin(groups, groups[1])
        self.sp_item = self._spin([], "")
        self.sp_group.bind(text=lambda inst, v: self._pick_group())
        self.sp_item.bind(text=lambda inst, v: self._pick_item())
        c.add_widget(self.sp_group)
        c.add_widget(self.sp_item)
        self.lbl_book_en = self._label("", 11, P["a2"])
        c.add_widget(self.lbl_book_en)
        self.lbl_book_text = self._label_hi("", 13)
        c.add_widget(self.lbl_book_text)
        c.add_widget(heading("TICK THE RULES ON YOUR CHART"))
        self.book_buttons = []
        for i in range(MAX_BOOK_RULES):
            b = HudButton(text="", accent=P["a1"], height=46)
            b.font_size = sp(11)
            if self.font_hi:
                b.font_name = self.font_hi
            b.bind(on_release=lambda inst, k=i: self.toggle_pattern(k))
            self.book_buttons.append(b)
            c.add_widget(b)
        self.lbl_book_rating = self._label("", 12)
        c.add_widget(self.lbl_book_rating)
        self.lbl_book_rating_hi = self._label_hi("", 12)
        c.add_widget(self.lbl_book_rating_hi)
        self.bk_symbol = self._ti("symbol or pair (optional)")
        self.bk_tf = self._spin(TIMEFRAMES, "15M")
        c.add_widget(self._row(self.bk_symbol, self.bk_tf))
        self.bk_prices = self._ti("your own prices, for example: low 95.2, high 97.0")
        self.bk_note = self._ti("your notes")
        self.bk_invalid = self._ti("YOUR invalidation level: where the idea is wrong (required)")
        for w in (self.bk_prices, self.bk_note, self.bk_invalid):
            c.add_widget(w)
        c.add_widget(self._btn("REVIEW AND SAVE TO PRACTICE JOURNAL", self.review_pattern, P["up"], True))
        c.add_widget(self._label("Pattern notes are review notes: they can be saved even while PRACTICE is locked.", 11,
                                 P["muted"]))
        self.lbl_book_status = self._label("", 12)
        c.add_widget(self.lbl_book_status)
        self.lbl_book_summary = self._label("", 11, P["muted"])
        c.add_widget(self.lbl_book_summary)
        self._pick_group()
        return c

    def _pick_group(self):
        keys = book_keys(self.sp_group.text)
        self._titles = dict((book_title(k), k) for k in keys)
        names = list(self._titles)
        self.sp_item.values = names
        if self.sp_item.text not in self._titles:
            self.sp_item.text = names[0] if names else ""
        self._pick_item()

    def _pick_item(self):
        self.book_key = self._titles.get(self.sp_item.text, "")
        self.refresh_books()

    def refresh_books(self):
        """Redraws the guide text, the tick list and the rating of the picked item."""
        key = self.book_key
        item = book_item(key)
        if item is None:
            self.lbl_book_en.text = ""
            self.lbl_book_text.text = ""
            self.lbl_book_rating.text = ""
            self.lbl_book_rating_hi.text = ""
            for b in self.book_buttons:
                _show(b, False)
            return
        self.lbl_book_en.text = esc(item["note_en"])
        self.lbl_book_text.text = esc(book_text(key))
        rules = book_rules(key)
        ticks = self.state.pticks.get(key)
        for i, b in enumerate(self.book_buttons):
            if i < len(rules):
                b.text = ("(x) " if ticks[i] else "( ) ") + rules[i]
                _show(b, True)
            else:
                _show(b, False)
        r = self.state.pticks.rate(key)
        self.lbl_book_rating.text = esc(r["text"])
        self.lbl_book_rating_hi.text = esc(r["text_hi"])

    def toggle_pattern(self, index):
        key = self.book_key
        if not key:
            return
        cur = self.state.pticks.get(key)
        if index >= len(cur):
            return
        self.state.pticks.set_tick(key, index, not cur[index])
        self._save()
        self.refresh_books()

    def review_pattern(self):
        key = self.book_key
        if not key:
            self.lbl_book_status.text = "Pick an item first."
            return
        if not self.bk_invalid.text.strip():
            self.lbl_book_status.text = "Write YOUR invalidation level first: where the idea is proven wrong."
            return
        r = self.state.pticks.rate(key)
        text = ("%s  |  %s\nRules ticked: %d of %d\nPrices: %s\nInvalidation: %s\nThis is a PRACTICE note, not an "
                "order. A pattern is a tendency, not a promise." % (
                    book_title(key), self.bk_tf.text, r["ticked"], r["total"], self.bk_prices.text or "-",
                    self.bk_invalid.text))
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        box.add_widget(AutoLabel(text=esc(text), font_size=sp(13)))
        pop = hud_popup(title="Confirm pattern note", content=box, size_hint=(0.92, None), height=dp(340))
        ok = HudButton(text="CONFIRM", accent=P["up"], filled=True, height=46)
        ok.bind(on_release=lambda inst: (pop.dismiss(), self._commit_pattern()))
        no = HudButton(text="CANCEL", accent=P["a1"], height=46)
        no.bind(on_release=lambda inst: pop.dismiss())
        box.add_widget(ok)
        box.add_widget(no)
        pop.open()

    def _commit_pattern(self):
        res = self.state.save_pattern_note(self.book_key, self.bk_tf.text, self.bk_prices.text, self.bk_note.text,
                                           self.bk_invalid.text, self.bk_symbol.text, confirm=True)
        if res.get("ok"):
            e = res["entry"]
            self.lbl_book_status.text = esc("Saved. %s %s: %d of %d rules ticked%s." % (
                e["name"], e["tf"], e["ticked"], e["total"], " (all)" if e["ready"] else ""))
            for w in (self.bk_prices, self.bk_note, self.bk_invalid):
                w.text = ""
        else:
            self.lbl_book_status.text = esc("Not saved: %s" % res.get("why", "check the note"))
        self.refresh()

    # ------------------------------------------------------------------ #
    # 4 practice entry
    # ------------------------------------------------------------------ #
    def _card_practice(self):
        c = self._card("PRACTICE ENTRY (needs your CONFIRM)", P["up"])
        c.add_widget(self._label("A practice entry is a note of a made-up trade and its result. It is never an order.",
                                 11, P["muted"]))
        self.pr_symbol = self._ti("symbol or pair")
        self.pr_side = self._spin(("BUY", "SELL"), "BUY")
        c.add_widget(self._row(self.pr_symbol, self.pr_side))
        self.pr_entry = self._ti("entry", True)
        self.pr_stop = self._ti("stop-loss", True)
        self.pr_target = self._ti("target", True)
        c.add_widget(self._row(self.pr_entry, self.pr_stop, self.pr_target))
        self.pr_result = self._spin(("WIN", "LOSS", "BREAKEVEN"), "WIN")
        self.pr_r = self._ti("result in R (for example 2)", True)
        c.add_widget(self._row(self.pr_result, self.pr_r))
        self.pr_mistake = self._spin(("NO MISTAKE", "I BROKE A RULE"), "NO MISTAKE")
        c.add_widget(self.pr_mistake)
        self.pr_note = self._ti("note (optional)")
        c.add_widget(self.pr_note)
        c.add_widget(self._btn("REVIEW ENTRY", self.review_entry, P["up"], True))
        self.lbl_practice = self._label("", 12)
        c.add_widget(self.lbl_practice)
        return c

    def _entry_values(self):
        try:
            r = abs(float(self.pr_r.text or 0))
        except ValueError:
            r = 0.0
        kind = self.pr_result.text
        r = r if kind == "WIN" else (-r if kind == "LOSS" else 0.0)
        return {"symbol": self.pr_symbol.text.strip(), "side": self.pr_side.text, "entry": self.pr_entry.text,
                "stop": self.pr_stop.text, "target": self.pr_target.text, "result_r": r,
                "mistake": self.pr_mistake.text != "NO MISTAKE", "note": self.pr_note.text}

    def review_entry(self):
        if not self.state.guard.can_practice():
            self.lbl_practice.text = esc(self.state.guard.status()["text"])
            return
        v = self._entry_values()
        if not v["symbol"]:
            self.lbl_practice.text = "Write the symbol first."
            return
        text = ("%s %s  entry %s  stop %s  target %s\nResult %+.2fR  |  %s\nThis is a PRACTICE note, not an order." % (
            v["symbol"].upper(), v["side"], v["entry"], v["stop"], v["target"], v["result_r"],
            "RULE BROKEN" if v["mistake"] else "no mistake"))
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        box.add_widget(AutoLabel(text=esc(text), font_size=sp(13)))
        pop = hud_popup(title="Confirm practice entry", content=box, size_hint=(0.92, None), height=dp(300))
        ok = HudButton(text="CONFIRM", accent=P["up"], filled=True, height=46)
        ok.bind(on_release=lambda inst: (pop.dismiss(), self._commit_entry(v)))
        no = HudButton(text="CANCEL", accent=P["a1"], height=46)
        no.bind(on_release=lambda inst: pop.dismiss())
        box.add_widget(ok)
        box.add_widget(no)
        pop.open()

    def _commit_entry(self, v):
        res = self.state.practice(v["symbol"], v["side"], v["entry"], v["stop"], v["target"], v["result_r"],
                                  v["mistake"], v["note"], confirm=True)
        if res.get("ok"):
            self.lbl_practice.text = esc("Saved. " + res["guard"]["text"])
        else:
            self.lbl_practice.text = esc("Not saved: %s" % res.get("why", "check the numbers"))
        self.refresh()

    # ------------------------------------------------------------------ #
    # 5 three-agent check
    # ------------------------------------------------------------------ #
    def _card_agents(self):
        c = self._card("THREE-AGENT CHECK", P["a2"])
        c.add_widget(self._label("ANALYST states the case, RISK checks the stop and the 1 percent size, CHALLENGER argues "
                                 "the other side. Any disagreement means WAIT.", 11, P["muted"]))
        c.add_widget(self._btn("CHECK THE HUD SYMBOL", self.run_check, P["a2"], True))
        self.lbl_check = self._label("Needs live data. Without it the answer is %s." % NO_LIVE_DATA, 12)
        c.add_widget(self.lbl_check)
        return c

    def run_check(self):
        try:
            capital = float(self.in_calc["capital"].text or 0)
        except ValueError:
            capital = 0.0
        try:
            analysis = self.get_analysis()
        except Exception as exc:
            analysis = {"live": False}
            self.say("Agent check: %s" % str(exc)[:60])
        self.lbl_check.text = esc(cross_check(analysis, capital)["text"])

    # ------------------------------------------------------------------ #
    # 6 journal
    # ------------------------------------------------------------------ #
    def _card_journal(self):
        c = self._card("MISTAKE JOURNAL", P["danger"])
        self.jr_rule = self._spin(RULES, RULES[0])
        self.jr_risk = self._ti("risk used, percent", True)
        c.add_widget(self._row(self.jr_rule, self.jr_risk))
        self.jr_what = self._ti("where did it go wrong?")
        self.jr_lesson = self._ti("lesson for next time")
        c.add_widget(self.jr_what)
        c.add_widget(self.jr_lesson)
        c.add_widget(self._btn("ADD TO JOURNAL", self.add_journal, P["danger"]))
        self.lbl_journal = self._label("", 12)
        c.add_widget(self.lbl_journal)
        return c

    def add_journal(self):
        res = self.state.journal.add(self.jr_rule.text, self.jr_risk.text or 0, self.jr_what.text, self.jr_lesson.text)
        if res.get("ok"):
            self.jr_what.text = ""
            self.jr_lesson.text = ""
            self._save()
            self.say("Journal entry saved.")
        else:
            self.say("Journal: %s" % res.get("why", "check the entry"))
        self.refresh()

    # ------------------------------------------------------------------ #
    # 7 chart and setup notes
    # ------------------------------------------------------------------ #
    def _card_notes(self):
        c = self._card("CHART AND SETUP NOTES", P["a1"])
        c.add_widget(self._label("Write a setup you saw on any chart (TradingView or another tool). Levels are only text "
                                 "you type here. Tick the checklist honestly.", 11, P["muted"]))
        self.nt_symbol = self._ti("symbol or pair")
        self.nt_tool = self._ti("charting tool (optional)")
        c.add_widget(self._row(self.nt_symbol, self.nt_tool))
        self.nt_tf = self._spin(TIMEFRAMES, "15M")
        self.nt_bias = self._spin(BIASES, "WAIT")
        c.add_widget(self._row(self.nt_tf, self.nt_bias))
        self.nt_trigger = self._ti("trigger, for example: close above the level")
        self.nt_invalid = self._ti("invalidation: where the idea is wrong")
        self.nt_note = self._ti("note")
        for w in (self.nt_trigger, self.nt_invalid, self.nt_note):
            c.add_widget(w)
        self.setup_buttons = []
        for i, text in enumerate(SETUP_CHECKLIST):
            b = self._tick_button("SETUP", i, text)
            self.setup_buttons.append(b)
            c.add_widget(b)
        self.lbl_rating = self._label("", 12)
        c.add_widget(self.lbl_rating)
        c.add_widget(self._btn("SAVE NOTE", self.save_note, P["a1"], True))
        self.lbl_notes = self._label("", 11, P["muted"])
        c.add_widget(self.lbl_notes)
        return c

    def save_note(self):
        res = self.state.notes.add(self.nt_symbol.text, self.nt_tool.text, self.nt_tf.text, self.nt_bias.text,
                                   self.nt_trigger.text, self.nt_invalid.text, self.nt_note.text,
                                   self.state.checks.get("SETUP"))
        if res.get("ok"):
            for w in (self.nt_trigger, self.nt_invalid, self.nt_note):
                w.text = ""
            self.state.checks.clear("SETUP")
            self._save()
            self.say("Note saved. %s" % res["rating"]["text"])
        else:
            self.say("Note: %s" % res.get("why", "check the note"))
        self.refresh()

    # ------------------------------------------------------------------ #
    # 8 checklists
    # ------------------------------------------------------------------ #
    def _card_lists(self):
        c = self._card("CHECKLISTS FOR TODAY", P["up"])
        self.lbl_phase = self._label("", 12, P["a2"])
        c.add_widget(self.lbl_phase)
        c.add_widget(heading("SCREENER CRITERIA (watchlist)"))
        self.check_buttons["SCREENER"] = []
        for i, text in enumerate(SCREENER_CRITERIA):
            b = self._tick_button("SCREENER", i, text)
            self.check_buttons["SCREENER"].append(b)
            c.add_widget(b)
        c.add_widget(heading("MARKET TIME AND NEWS MEMORY"))
        self.check_buttons["MARKET"] = []
        for i, text in enumerate(MARKET_MEMORY):
            b = self._tick_button("MARKET", i, text)
            self.check_buttons["MARKET"].append(b)
            c.add_widget(b)
        c.add_widget(self._btn("CLEAR TODAY'S TICKS", self.clear_ticks, P["a1"]))
        return c

    def _tick_button(self, which, index, text):
        b = HudButton(text="( ) " + text, accent=P["a1"], height=46)
        b.font_size = sp(11)
        b.bind(on_release=lambda inst: self.toggle(which, index))
        b._tick_text = text
        return b

    def toggle(self, which, index):
        now = self.state.checks.get(which)
        self.state.checks.set_tick(which, index, not (index < len(now) and now[index]))
        self._save()
        self.refresh()

    def clear_ticks(self):
        for which in ("SETUP", "SCREENER", "MARKET"):
            self.state.checks.clear(which)
        self._save()
        self.refresh()

    # ------------------------------------------------------------------ #
    # refresh
    # ------------------------------------------------------------------ #
    def refresh(self):
        """Redraws every text from the state. Safe to call at any time."""
        st = self.state
        g = st.guard.status()
        if g["locked"]:
            self.badge_guard.set("PRACTICE LOCKED", "red", "lock")
        else:
            self.badge_guard.set("PRACTICE OPEN", "green", "lock")
        self.lbl_guard.text = esc(g["text"] + "  (locks at %d mistakes in a row or %g%% loss in a day)" % (
            MAX_MISTAKES_IN_A_ROW, MAX_DAILY_LOSS_PCT))
        pr = st.tracker.progress()
        self.lbl_progress.text = esc(pr["text"])
        self.lbl_perf.text = esc(st.tracker.performance()["text"])
        last = st.tracker.history[-5:]
        self.lbl_hist.text = esc("Last practice: " + (" | ".join("%s %s %+.1fR" % (x["symbol"], x["side"], x["r"])
                                                                 for x in reversed(last)) if last else "none yet"))
        self.lbl_journal.text = esc(st.journal.summary())
        notes = st.notes.notes[-3:]
        self.lbl_notes.text = esc("Last notes: " + (" | ".join("%s %s %s %s" % (n["symbol"], n["tf"], n["bias"],
                                                                                "READY" if n["ready"] else "WAIT")
                                                               for n in reversed(notes)) if notes else "none yet"))
        setup_ticks = st.checks.get("SETUP")
        self.lbl_rating.text = esc(st.notes.rate(setup_ticks)["text"])
        for which, buttons in (("SETUP", self.setup_buttons), ("SCREENER", self.check_buttons["SCREENER"]),
                               ("MARKET", self.check_buttons["MARKET"])):
            ticks = st.checks.get(which)
            for i, b in enumerate(buttons):
                on = i < len(ticks) and ticks[i]
                b.text = ("(x) " if on else "( ) ") + b._tick_text
        self.refresh_books()
        self.lbl_book_summary.text = esc(st.patterns.summary())
        now = _ist_now()
        self.lbl_phase.text = esc("%s  Screener %s. Market memory %s." % (
            market_phase(now.hour, now.minute, now.weekday()), st.checks.text("SCREENER"), st.checks.text("MARKET")))
