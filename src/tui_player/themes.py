"""Темы оформления плеера."""

from __future__ import annotations

from textual.theme import Theme

# Чёрный фон и лаймовый акцент.
LIME = "#b4dd1e"


def mix_color(low: str, high: str, t: float) -> str:
    """Линейно смешивает два #rrggbb: t=0 → low, t=1 → high."""
    t = max(0.0, min(1.0, t))

    def channels(color: str) -> tuple[int, int, int]:
        color = color.lstrip("#")
        return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)

    a = channels(low)
    b = channels(high)
    return "#" + "".join(
        f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b)
    )

BRATTY = Theme(
    name="bratty",
    dark=True,
    primary=LIME,
    secondary=LIME,
    accent=LIME,
    success=LIME,
    warning="#d7c81e",
    error="#ff4d4d",
    foreground="#e8e8e8",
    background="#000000",
    surface="#000000",
    panel="#0a0a0a",
)
