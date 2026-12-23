"""Provider-neutral, read-only market connector contracts for Titan Matic.

No credentials, network clients, mock market data, or broker order methods are
provided. The safe default is offline and no action.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from math import isfinite
from typing import FrozenSet, Optional, Sequence, Tuple


class MarketCategory(str, Enum):
    FOREX = "FOREX"
    INDIAN_EQUITY = "INDIAN_EQUITY"
    INDIAN_INDEX = "INDIAN_INDEX"
    CRYPTO = "CRYPTO"
    BROKER_PLATFORM = "BROKER_PLATFORM"


class HealthState(str, Enum):
    NOT_CONFIGURED = "NOT_CONFIGURED"
    OFFLINE = "OFFLINE"
    CONNECTING = "CONNECTING"
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    STALE = "STALE"
    ERROR = "ERROR"


class DataState(str, Enum):
    LIVE = "LIVE"
    STALE = "STALE"
    OFFLINE = "OFFLINE"
    ERROR = "ERROR"
    UNAVAILABLE = "UNAVAILABLE"


class SafeDecision(str, Enum):
    WAIT = "WAIT"
    NO_ACTION = "NO-ACTION"


class ConnectorContractError(ValueError):
    """Raised when a connector returns malformed or unsafe market data."""


def _require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ConnectorContractError("%s must be timezone-aware" % field_name)


@dataclass(frozen=True)
class HealthReport:
    provider_id: str
    state: HealthState = HealthState.NOT_CONFIGURED
    checked_at: Optional[datetime] = None
    last_success_at: Optional[datetime] = None
    supported_markets: FrozenSet[MarketCategory] = field(default_factory=frozenset)
    capabilities: FrozenSet[str] = field(default_factory=frozenset)
    reason: str = "Provider is not configured"

    def __post_init__(self) -> None:
        if not self.provider_id.strip():
            raise ConnectorContractError("provider_id cannot be empty")
        for name, value in (("checked_at", self.checked_at), ("last_success_at", self.last_success_at)):
            if value is not None:
                _require_aware(value, name)
        if any(not item or item.strip() != item for item in self.capabilities):
            raise ConnectorContractError("capabilities must be non-empty trimmed strings")


@dataclass(frozen=True)
class OHLCVBar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None

    def __post_init__(self) -> None:
        _require_aware(self.timestamp, "bar timestamp")
        values = (self.open, self.high, self.low, self.close)
        if not all(isfinite(float(value)) for value in values):
            raise ConnectorContractError("OHLC values must be finite")
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close):
            raise ConnectorContractError("bar violates low <= open/close <= high")
        if self.low > self.high:
            raise ConnectorContractError("bar low cannot exceed high")
        if self.volume is not None and (not isfinite(float(self.volume)) or self.volume < 0):
            raise ConnectorContractError("volume must be finite and non-negative")


@dataclass(frozen=True)
class MarketSnapshot:
    provider_id: str
    market: MarketCategory
    symbol: str
    timeframe: str
    data_state: DataState
    source_timestamp: Optional[datetime] = None
    received_at: Optional[datetime] = None
    bars: Tuple[OHLCVBar, ...] = ()
    quote: Optional[float] = None
    reason: str = ""
    is_live: bool = False

    def __post_init__(self) -> None:
        if not self.provider_id.strip() or not self.symbol.strip() or not self.timeframe.strip():
            raise ConnectorContractError("provider_id, symbol, and timeframe are required")
        for name, value in (("source_timestamp", self.source_timestamp), ("received_at", self.received_at)):
            if value is not None:
                _require_aware(value, name)
        if self.quote is not None and not isfinite(float(self.quote)):
            raise ConnectorContractError("quote must be finite")
        if self.data_state in (DataState.OFFLINE, DataState.UNAVAILABLE, DataState.ERROR):
            if self.bars or self.quote is not None or self.is_live:
                raise ConnectorContractError("unavailable snapshots cannot contain market values")
        if self.is_live and self.data_state is not DataState.LIVE:
            raise ConnectorContractError("is_live requires data_state LIVE")
        stamps = [bar.timestamp for bar in self.bars]
        if stamps != sorted(stamps) or len(stamps) != len(set(stamps)):
            raise ConnectorContractError("bars must be strictly time-ordered")

    @property
    def usable_for_analysis(self) -> bool:
        return self.data_state is DataState.LIVE and self.is_live and bool(self.bars)

    @property
    def safe_decision(self) -> SafeDecision:
        # This connector contract never makes a trading decision.
        return SafeDecision.WAIT


class ConnectorAdapter:
    """Abstract read-only adapter contract. Implementations must be side-effect-free on import."""

    provider_id = "abstract"
    supported_markets: FrozenSet[MarketCategory] = frozenset()
    capabilities: FrozenSet[str] = frozenset()

    def health(self) -> HealthReport:
        raise NotImplementedError

    def fetch_snapshot(self, market: MarketCategory, symbol: str, timeframe: str) -> MarketSnapshot:
        raise NotImplementedError

    def close(self) -> None:
        """Release provider resources. Safe to call more than once."""
        return None


class OfflineConnector(ConnectorAdapter):
    """Default adapter. It returns explicit no-data state and never fabricates candles."""

    provider_id = "offline"
    supported_markets = frozenset(MarketCategory)
    capabilities = frozenset(("health",))

    def health(self) -> HealthReport:
        return HealthReport(
            provider_id=self.provider_id,
            state=HealthState.OFFLINE,
            checked_at=datetime.now(timezone.utc),
            supported_markets=self.supported_markets,
            capabilities=self.capabilities,
            reason="OFFLINE / NO LIVE DATA",
        )

    def fetch_snapshot(self, market: MarketCategory, symbol: str, timeframe: str) -> MarketSnapshot:
        return MarketSnapshot(
            provider_id=self.provider_id,
            market=market,
            symbol=symbol,
            timeframe=timeframe,
            data_state=DataState.OFFLINE,
            received_at=datetime.now(timezone.utc),
            bars=(),
            quote=None,
            reason="OFFLINE / NO LIVE DATA",
            is_live=False,
        )


def validate_snapshot(snapshot: MarketSnapshot) -> MarketSnapshot:
    """Return a validated snapshot or raise; live is not inferred from connectivity."""
    if snapshot.data_state is DataState.LIVE and not snapshot.is_live:
        raise ConnectorContractError("LIVE data state requires explicit live provenance")
    if snapshot.data_state is not DataState.LIVE and (snapshot.bars or snapshot.quote is not None):
        raise ConnectorContractError("non-live data cannot be presented as current market data")
    return snapshot
