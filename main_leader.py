"""main_leader.py - the MAIN AI LEADER (the coordinator).

What it does:
  * Reads a job in plain words (English, Hindi or Hinglish), splits it into small steps and gives each step to the
    right part of the app: the SCANNER, the VIEW SERVER, the UI / CARDS, the BUILD CHECK, VOICE or RISK.
  * run() carries out only the safe steps (read-only things like a scan, a status, opening a screen).

What it can NEVER do (hard rules in this file):
  * It never places, changes or cancels an order. An order word in the job becomes a "needs YOUR manual CONFIRM"
    step that is shown and not run. There is no handler for orders, so nothing can run even by mistake.
  * It never changes a safety setting: ARM / DISARM, LIVE unlock, PIN, risk limits, kill switch. Those steps are
    blocked and shown with the reason. Only the user, with the buttons, can do them.
  * It never calls the network or a key store. It only calls the handlers the app gives it, and only for the actions
    in SAFE_ACTIONS. A handler error is caught and shown; it never stops the app.
Pure Python, no Kivy, no imports of the broker or of any order code.
"""
import re
from typing import Callable, Dict, List, Optional

MAX_STEPS = 8
MAX_TEXT = 400

# the only actions the leader may run on its own
SAFE_ACTIONS = ("scan_watchlist", "best_chart", "status", "view_check", "build_check", "open_screen", "voice_status")

ORDER_WORDS = ("buy", "sell", "order", "trade now", "place", "square off", "squareoff", "exit all", "panic",
               "kharid", "bech", "becho", "kharido", "invest")
SAFETY_WORDS = ("arm", "disarm", "unlock", "live mode", "go live", "pin", "kill switch", "risk limit", "stop loss limit",
                "daily loss", "reset risk", "change risk", "remove limit", "turn off safety", "bypass")

# part of the app -> (words that point to it, action, screen, plain label)
ROUTES = (
    ("SCANNER", ("scan", "market", "chart", "momentum", "strong", "weak", "watchlist", "best", "konsa", "sabse"),
     "scan_watchlist", "scan", "Scan all charts"),
    ("SCANNER", ("best", "sabse", "which chart", "konsa chart", "strong chart"), "best_chart", "scan", "Pick the best chart"),
    ("VIEW SERVER", ("view", "feed", "live data", "server", "stale", "purana", "data"), "view_check", "config",
     "Check the live feed"),
    ("UI / CARDS", ("card", "ui", "design", "screen", "ticket", "neon", "layout", "tab"), "open_screen", "hud",
     "Open the trading screen"),
    ("BUILD / CHECK", ("build", "github", "check", "error", "verify", "file", "module"), "build_check", "config",
     "Check that every module is present"),
    ("VOICE", ("voice", "mic", "speak", "bol", "awaaz"), "voice_status", "hud", "Check the voice"),
    ("STATUS", ("status", "report", "summary", "halat", "kya chal"), "status", "hud", "Read the system status"),
)


class Step:
    """One small job for one part of the app."""

    def __init__(self, module: str, action: str, label: str, screen: str = "", state: str = "SAFE", why: str = ""):
        self.module, self.action, self.label, self.screen = module, action, label, screen
        self.state = state                       # SAFE = may run, CONFIRM = needs the user's manual CONFIRM, BLOCKED
        self.why = why
        self.result = ""

    def line(self) -> str:
        tag = {"SAFE": "RUN", "CONFIRM": "NEEDS YOUR CONFIRM", "BLOCKED": "BLOCKED"}[self.state]
        out = "[%s] %s: %s" % (tag, self.module, self.label)
        if self.why:
            out += "  (%s)" % self.why
        if self.result:
            out += "\n    -> %s" % self.result
        return out


class Plan:
    def __init__(self, job: str, steps: List[Step]):
        self.job, self.steps = job, steps

    def safe_steps(self) -> List[Step]:
        return [s for s in self.steps if s.state == "SAFE" and s.action in SAFE_ACTIONS]

    def text(self) -> str:
        if not self.steps:
            return "MAIN AI LEADER: I did not find a step in that. Try: scan the market and tell the best chart."
        lines = ["MAIN AI LEADER plan (%d steps):" % len(self.steps)]
        lines += [s.line() for s in self.steps]
        lines.append("I never place orders or change safety settings. Orders only happen with your CONFIRM button.")
        return "\n".join(lines)


def _clean(text) -> str:
    return " ".join(re.sub(r"[^a-z0-9\u0900-\u097f/%\- ]", " ", str(text or "").lower()[:MAX_TEXT]).split())


def _has(text: str, words) -> bool:
    """True when one of the words is in the text. A word matches a whole word or the start of a longer word
    (scan -> scanning). So 'order' does not match 'border'."""
    tokens = text.split()
    for w in words:
        if " " in w:
            if w in text:
                return True
        elif any(t == w or (len(w) >= 4 and t.startswith(w)) for t in tokens):
            return True
    return False


def _clauses(text: str) -> List[str]:
    parts = re.split(r"\b(?:and|then|aur|phir|fir|after that)\b|[,;.]", text)
    return [p.strip() for p in parts if p.strip()]


class MainAILeader:
    """Splits a job into steps and runs the safe ones through handlers supplied by the app."""

    def plan(self, job: str) -> Plan:
        steps: List[Step] = []
        seen = set()
        for clause in _clauses(_clean(job)):
            if _has(clause, SAFETY_WORDS):
                key = ("RISK", "safety")
                if key not in seen:
                    seen.add(key)
                    steps.append(Step("RISK", "safety_change", "Change a safety setting", state="BLOCKED",
                                      why="only you can do this with the ARM, LIVE and PIN buttons"))
                continue
            if _has(clause, ORDER_WORDS):
                key = ("RISK", "order")
                if key not in seen:
                    seen.add(key)
                    steps.append(Step("RISK", "order", "Place an order", screen="hud", state="CONFIRM",
                                      why="use the ORDER TICKET, then CONFIRM yourself"))
                continue
            for module, words, action, screen, label in ROUTES:
                if _has(clause, words) and (module, action) not in seen:
                    seen.add((module, action))
                    steps.append(Step(module, action, label, screen))
            if len(steps) >= MAX_STEPS:
                break
        return Plan(str(job or "")[:MAX_TEXT], steps[:MAX_STEPS])

    def run(self, plan: Plan, handlers: Dict[str, Callable[[], Optional[str]]]) -> List[str]:
        """Runs only SAFE steps that have a handler. Every result (or error) is written on the step."""
        done = []
        for step in plan.safe_steps():
            fn = handlers.get(step.action)
            if fn is None:
                step.result = "no handler, skipped"
                continue
            try:
                out = fn()
                step.result = str(out)[:160] if out else "done"
            except Exception as exc:
                step.result = "error: %s" % str(exc)[:100]
            done.append(step.action)
        return done
