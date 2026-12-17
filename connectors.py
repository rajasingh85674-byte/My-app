"""connectors.py - the plug-in place for new data feeds and brokers.

How to add one later (3 steps):
  1. Write a class like MyData (data) or MyBroker (broker) below, with the same method names.
  2. Call register_data(MyData()) or register_broker(MyBroker()) once at start-up.
  3. It then shows in CONFIG > CONNECTORS and the order ticket can name it.

Safety: a connector can NEVER place an order by itself. The only road to an order is the CONFIRM button in
main.py (confirm_pending -> _start_order). A broker connector only tells the ticket its name, status and limits.
No key is stored here. Keys stay in the private key store (CredentialStore) and are read by the connector itself.
"""
from typing import Dict, List


class DataConnector:
    """A source of candles. Copy this class for a new data feed."""
    name = "DATA"
    kind = "data"

    def status(self) -> str:
        """One short plain line: CONNECTED, NOT CONFIGURED, or the reason it fails."""
        return "NOT CONFIGURED"

    def candles(self, symbol: str, minutes: int = 1, count: int = 200) -> list:
        """Real candles (objects with o, h, l, c, v, t) or raise an exception. Never invent data."""
        raise NotImplementedError("candles() is not written for this connector")


class BrokerConnector:
    """A broker. Copy this class for a new broker. It describes the broker; it does not send orders."""
    name = "BROKER"
    kind = "broker"
    markets = ("NSE",)

    def status(self) -> str:
        return "NOT CONFIGURED"

    def limits(self) -> str:
        """One plain line for the order ticket, for example 'max 5000 units, stop-loss attached'."""
        return "limits unknown"


_REGISTRY: Dict[str, object] = {}
MAX_CONNECTORS = 12


def _register(obj) -> bool:
    name = str(getattr(obj, "name", "") or "").strip().upper()
    if not name or not callable(getattr(obj, "status", None)):
        return False
    if name not in _REGISTRY and len(_REGISTRY) >= MAX_CONNECTORS:
        return False
    _REGISTRY[name] = obj
    return True


def register_data(obj) -> bool:
    return _register(obj)


def register_broker(obj) -> bool:
    return _register(obj)


def unregister(name) -> None:
    _REGISTRY.pop(str(name).upper(), None)


def names() -> List[str]:
    return sorted(_REGISTRY)


def describe() -> str:
    """One line per connector for the CONFIG card."""
    if not _REGISTRY:
        return "No connector registered yet."
    lines = []
    for key in sorted(_REGISTRY):
        obj = _REGISTRY[key]
        try:
            st = str(obj.status())[:60]
        except Exception as exc:
            st = "error: %s" % str(exc)[:40]
        lines.append("%s  (%s)  %s" % (key, getattr(obj, "kind", "?"), st))
    return "\n".join(lines)


class StaticConnector(DataConnector):
    """A read-only label for something the app already has (Yahoo feed, OANDA, Upstox, Kite)."""

    def __init__(self, name, kind, status_fn):
        self.name = name
        self.kind = kind
        self._status_fn = status_fn

    def status(self) -> str:
        return self._status_fn()
