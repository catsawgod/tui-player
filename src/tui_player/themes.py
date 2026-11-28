"""Темы оформления плеера."""

from __future__ import annotations

from textual.theme import Theme

# Чёрный фон и лаймовый акцент.
LIME = "#b4dd1e"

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
