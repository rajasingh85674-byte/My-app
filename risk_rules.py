"""Pure, deny-by-default risk checks for Titan Matic.

This module calculates readiness only. It does not recommend trades, place orders,
or talk to a broker. Default output is WAIT / NO-ACTION.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite
from typing import Optional, Tuple

MAX_RISK_PER_TRADE_FRACTION = 0.01
MAX_DAILY_LOSS_FRACTION = 0.03
COOLDOWN_MINUTES_AFTER_LOSS = 30


@dataclass(frozen=True)
class RiskResult:
    approved_for_manual_review: bool
    decision: str
    action: str
    reasons: Tuple[str, ...]
    trade_risk_limit: Optional[float]
    daily_loss_limit: Optional[float]
    projected_daily_loss: Optional[float]
    cooldown_until: Optional[datetime]


def _valid_amount(value: float, name: str, *, allow_zero: bool = False) -> float:
    number = float(value)
    if not isfinite(number):
        raise ValueError("%s must be finite" % name)
    if number < 0 or (number == 0 and not allow_zero):
        raise ValueError("%s must be %s" % (name, "non-negative" if allow_zero else "positive"))
    return number


def _aware_utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("%s must be timezone-aware" % name)
    return value.astimezone(timezone.utc)


def evaluate_risk(
    *,
    current_equity: float,
    session_starting_equity: float,
    estimated_trade_risk: float,
    realized_daily_loss: float = 0.0,
    last_loss_at: Optional[datetime] = None,
    now: Optional[datetime] = None,
    live_data_available: bool = False,
    manual_confirmation: bool = False,
) -> RiskResult:
    """Check hard limits and return readiness; never execute an action.

    `estimated_trade_risk` and `realized_daily_loss` are non-negative account-base
    currency amounts. The daily cap uses session-starting equity. Proposed risk is
    added to realized daily loss when checking the projected session cap.
    """
    reasons = []
    trade_limit = None
    daily_limit = None
    projected_loss = None
    cooldown_until = None

    try:
        equity = _valid_amount(current_equity, "current_equity")
        start_equity = _valid_amount(session_starting_equity, "session_starting_equity")
        trade_risk = _valid_amount(estimated_trade_risk, "estimated_trade_risk", allow_zero=True)
        realized_loss = _valid_amount(realized_daily_loss, "realized_daily_loss", allow_zero=True)
    except (TypeError, ValueError, OverflowError):
        reasons.append("INVALID_OR_MISSING_RISK_INPUT")
        equity = start_equity = trade_risk = realized_loss = None

    current_time = now if now is not None else datetime.now(timezone.utc)
    try:
        current_time = _aware_utc(current_time, "now")
    except (AttributeError, TypeError, ValueError):
        reasons.append("INVALID_CLOCK")
        current_time = None

    if equity is not None:
        trade_limit = equity * MAX_RISK_PER_TRADE_FRACTION
        if trade_risk is not None and trade_risk > trade_limit:
            reasons.append("PER_TRADE_RISK_LIMIT_EXCEEDED")
        if trade_risk == 0:
            reasons.append("TRADE_RISK_MUST_BE_POSITIVE")

    if start_equity is not None:
        daily_limit = start_equity * MAX_DAILY_LOSS_FRACTION
        if realized_loss is not None and trade_risk is not None:
            projected_loss = realized_loss + trade_risk
            if realized_loss >= daily_limit:
                reasons.append("DAILY_LOSS_CAP_REACHED")
            elif projected_loss > daily_limit:
                reasons.append("PROJECTED_DAILY_LOSS_CAP_EXCEEDED")

    if last_loss_at is not None:
        try:
            loss_time = _aware_utc(last_loss_at, "last_loss_at")
            cooldown_until = loss_time + timedelta(minutes=COOLDOWN_MINUTES_AFTER_LOSS)
            if current_time is None or current_time < cooldown_until:
                reasons.append("LOSS_COOLDOWN_ACTIVE")
        except (AttributeError, TypeError, ValueError):
            reasons.append("INVALID_LAST_LOSS_TIMESTAMP")

    if not live_data_available:
        reasons.append("OFFLINE_OR_NO_FRESH_LIVE_DATA")
    if not manual_confirmation:
        reasons.append("MANUAL_CONFIRMATION_REQUIRED")

    approved = not reasons
    return RiskResult(
        approved_for_manual_review=approved,
        decision="READY_FOR_MANUAL_REVIEW" if approved else "WAIT",
        action="NO-ACTION",
        reasons=tuple(reasons),
        trade_risk_limit=trade_limit,
        daily_loss_limit=daily_limit,
        projected_daily_loss=projected_loss,
        cooldown_until=cooldown_until,
    )
