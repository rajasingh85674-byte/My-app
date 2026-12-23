"""Additive visual tokens for Titan Matic's Kivy trading-terminal UI.

This module intentionally has no Kivy import side effects. Existing application
styles remain untouched until a maintainer opts into these tokens.
"""

from typing import Dict, Mapping, Tuple

Color = Tuple[float, float, float, float]

THEME: Dict[str, object] = {
    "background_hex": "#0b0e14",
    "panel_hex": "#121722",
    "border_hex": "#273142",
    "text_primary_hex": "#f2f5fa",
    "text_secondary_hex": "#a9b4c4",
    "accent_hex": "#4da3ff",
    "positive_hex": "#27c281",
    "negative_hex": "#ff5d68",
    "warning_hex": "#f0b44d",
    "disabled_hex": "#566173",
    "candle_unselected_opacity": 0.25,
    "min_touch_target_dp": 48,
}

BUTTON_STATES: Dict[str, Dict[str, str]] = {
    "normal": {
        "background": "#121722",
        "foreground": "#f2f5fa",
        "border": "#273142",
        "opacity": "1.0",
    },
    "active": {
        "background": "#19375b",
        "foreground": "#ffffff",
        "border": "#4da3ff",
        "opacity": "1.0",
    },
    "pressed": {
        "background": "#24528a",
        "foreground": "#ffffff",
        "border": "#76b8ff",
        "opacity": "1.0",
    },
    "disabled": {
        "background": "#171c25",
        "foreground": "#788396",
        "border": "#273142",
        "opacity": "0.62",
    },
}

HEALTH_COLORS: Dict[str, str] = {
    "NOT_CONFIGURED": "#788396",
    "OFFLINE": "#788396",
    "CONNECTING": "#f0b44d",
    "HEALTHY": "#27c281",
    "DEGRADED": "#f0b44d",
    "STALE": "#f0b44d",
    "ERROR": "#ff5d68",
}


def hex_to_rgba(value: str, alpha: float = 1.0) -> Color:
    """Convert #RRGGBB to Kivy's normalized RGBA tuple."""
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        raise ValueError("color must use #RRGGBB format")
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha must be between 0 and 1")
    try:
        rgb = tuple(int(value[i : i + 2], 16) / 255.0 for i in (1, 3, 5))
    except ValueError as exc:
        raise ValueError("color contains a non-hexadecimal value") from exc
    return (rgb[0], rgb[1], rgb[2], float(alpha))


def button_style(state: str) -> Mapping[str, str]:
    """Return an immutable-by-convention style mapping for a known button state."""
    try:
        return dict(BUTTON_STATES[state])
    except KeyError as exc:
        raise ValueError("state must be normal, active, pressed, or disabled") from exc


def candle_opacity(selected: bool) -> float:
    """Return the target candle alpha without changing app-wide opacity."""
    return 1.0 if selected else float(THEME["candle_unselected_opacity"])


def touch_target_dp() -> int:
    """Minimum interactive width/height to apply with Kivy dp()."""
    return int(THEME["min_touch_target_dp"])
