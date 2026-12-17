"""view_server.py - the live VIEW SERVER of Tactical Neural Matrix.

One small hub that holds the latest live data for the screens:
  channel "scan"  : one entry per market   {"row": scan row, "candles": [...]}   (SCAN cards and lists)
  channel "hud"   : one entry per market   {"price": ..., "source": ..., "t": last candle time}   (HUD, order ticket)
  channel "depth" : one entry per market   {"depth": {...}, "ltp": ..., "mode": ..., "age": ...}   (DEPTH tab)
  channel "index" : one entry per index    {"price": ..., "pct": ...}   (top tickers)

The rules that keep it honest:
  * Only real data is published by the app. The hub never creates, fills in or repeats a number by itself.
  * get() returns None when the hub is closed, the entry is missing, or the entry is older than the channel limit.
    A screen that gets None must show NO LIVE DATA.
  * Memory is bounded: at most MAX_KEYS entries per channel, at most MAX_SUBSCRIBERS listeners.
  * It never places an order and holds no key. A listener is only told "channel, key changed".
Thread safety: publish() may be called from a worker thread. Listeners run on that same thread, so a screen listener
must hand over to the screen thread itself (Clock.schedule_once).
"""
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

NO_LIVE_DATA = "NO LIVE DATA"
LIVE, DELAYED = "LIVE", "DELAYED"

MAX_AGE = {"scan": 900.0, "hud": 45.0, "depth": 45.0, "index": 1200.0}   # seconds before an entry counts as gone
MAX_KEYS = 200
MAX_SUBSCRIBERS = 20


class ViewServer:
    def __init__(self, clock: Callable[[], float] = time.time):
        self._clock = clock
        self._lock = threading.Lock()
        self._open = True
        self._data: Dict[str, Dict[str, Tuple[float, dict]]] = {c: {} for c in MAX_AGE}
        self._subs: List[Tuple[Optional[str], Callable[[str, str], None]]] = []

    # ---- open / close -------------------------------------------------------
    def is_open(self) -> bool:
        return self._open

    def open(self) -> None:
        self._open = True

    def close(self) -> None:
        """Closed hub: every get() answers None, so every screen shows NO LIVE DATA. Nothing is deleted."""
        self._open = False

    # ---- listeners ----------------------------------------------------------
    def subscribe(self, channel: Optional[str], callback: Callable[[str, str], None]) -> bool:
        """callback(channel, key) is called after every publish on that channel (None = every channel)."""
        with self._lock:
            if len(self._subs) >= MAX_SUBSCRIBERS or not callable(callback):
                return False
            self._subs.append((channel, callback))
            return True

    def unsubscribe(self, callback) -> None:
        with self._lock:
            self._subs = [s for s in self._subs if s[1] != callback]

    # ---- data ---------------------------------------------------------------
    def publish(self, channel: str, key: str, payload: dict) -> bool:
        """Stores one real entry. False when the hub is closed, the channel is unknown or the payload is not a dict."""
        if not self._open or channel not in self._data or not isinstance(payload, dict) or not key:
            return False
        with self._lock:
            store = self._data[channel]
            store[str(key)] = (self._clock(), payload)
            while len(store) > MAX_KEYS:
                oldest = min(store, key=lambda k: store[k][0])
                store.pop(oldest, None)
            subs = list(self._subs)
        for chan, cb in subs:
            if chan is None or chan == channel:
                try:
                    cb(channel, str(key))
                except Exception:
                    pass                                   # a broken listener must never stop the feed
        return True

    def age(self, channel: str, key: str) -> Optional[float]:
        with self._lock:
            item = self._data.get(channel, {}).get(str(key))
        return None if item is None else max(0.0, self._clock() - item[0])

    def get(self, channel: str, key: str) -> Optional[dict]:
        """The entry, or None (closed, missing, or too old). None means: show NO LIVE DATA."""
        if not self._open:
            return None
        with self._lock:
            item = self._data.get(channel, {}).get(str(key))
        if item is None:
            return None
        if self._clock() - item[0] > MAX_AGE.get(channel, 0.0):
            return None
        return item[1]

    def discard(self, channel: str, key: str) -> None:
        with self._lock:
            self._data.get(channel, {}).pop(str(key), None)

    def clear(self, channel: Optional[str] = None) -> None:
        with self._lock:
            for c in ([channel] if channel in self._data else list(self._data) if channel is None else []):
                self._data[c].clear()

    # ---- status -------------------------------------------------------------
    def state(self, channel: str) -> str:
        """LIVE (newest entry younger than a third of the limit), DELAYED (younger than the limit), else NO LIVE DATA."""
        if not self._open:
            return NO_LIVE_DATA
        limit = MAX_AGE.get(channel, 0.0)
        with self._lock:
            times = [t for t, _p in self._data.get(channel, {}).values()]
        if not times:
            return NO_LIVE_DATA
        age = self._clock() - max(times)
        if age <= limit / 3.0:
            return LIVE
        return DELAYED if age <= limit else NO_LIVE_DATA

    def count(self, channel: str) -> int:
        """How many entries are still fresh (not too old)."""
        if not self._open:
            return 0
        limit = MAX_AGE.get(channel, 0.0)
        with self._lock:
            return sum(1 for t, _p in self._data.get(channel, {}).values() if self._clock() - t <= limit)

    def state_line(self) -> str:
        """One short line for the connector list."""
        return "OPEN" if self._open else "CLOSED (every screen shows %s)" % NO_LIVE_DATA

    def summary(self) -> str:
        """The CONFIG card text."""
        lines = ["VIEW SERVER: %s" % ("OPEN" if self._open else "CLOSED")]
        names = {"scan": "SCAN cards", "hud": "HUD and order ticket", "depth": "DEPTH", "index": "Index tickers"}
        for c in ("scan", "hud", "depth", "index"):
            lines.append("%s: %s  (%d fresh)" % (names[c], self.state(c), self.count(c)))
        return "\n".join(lines)


def pump(view: ViewServer, connector, symbols, to_row, minutes: int = 1, count: int = 200) -> Tuple[int, int]:
    """Reads candles for every symbol from a data connector and publishes them to the "scan" channel.
    Only what the connector really returns is published; a symbol that fails is skipped and counted as bad.
    to_row(symbol, candles) builds the scan row (the app passes mentor.scan_row). Returns (published, bad)."""
    ok = bad = 0
    for sym in symbols:
        try:
            candles = connector.candles(sym, minutes, count)
            if not candles:
                raise ValueError("no candles")
            row = to_row(sym, candles)
        except Exception:
            bad += 1
            continue
        if view.publish("scan", sym, {"row": row, "candles": list(candles)}):
            ok += 1
        else:
            bad += 1
    return ok, bad
