"""Темы оформления плеера: акцент и фон → полная палитра и тема Textual."""

from __future__ import annotations

import re
from dataclasses import dataclass

from textual.theme import Theme

# Значения по умолчанию: чёрный фон и лаймовый акцент.
DEFAULT_ACCENT = "#b4dd1e"
DEFAULT_BACKGROUND = "#000000"
# Прежнее имя акцента по умолчанию (используется тестами и визуализаторами).
LIME = DEFAULT_ACCENT

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
THEME_NAME = "bratty"


def normalize_color(value: str) -> str:
    """Проверяет цвет вида #rrggbb и возвращает его в нижнем регистре."""
    if not isinstance(value, str):
        raise ValueError("color must be a #rrggbb string")
    color = value.strip()
    if not HEX_COLOR_RE.match(color):
        raise ValueError(f"invalid color {value!r}: expected #rrggbb")
    return color.lower()


def _rgb(color: str) -> tuple[int, int, int]:
    color = normalize_color(color).lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(
        f"{max(0, min(255, round(channel))):02x}" for channel in (r, g, b)
    )


def mix_color(low: str, high: str, t: float) -> str:
    """Линейно смешивает два #rrggbb: t=0 → low, t=1 → high."""
    t = max(0.0, min(1.0, t))
    a = _rgb(low)
    b = _rgb(high)
    return _hex(*(x + (y - x) * t for x, y in zip(a, b)))


def relative_luminance(color: str) -> float:
    """Относительная яркость по WCAG (0 — чёрный, 1 — белый)."""

    def linear(channel: int) -> float:
        value = channel / 255.0
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    r, g, b = _rgb(color)
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def contrast_ratio(first: str, second: str) -> float:
    """Контраст между двумя цветами от 1 до 21."""
    a = relative_luminance(first)
    b = relative_luminance(second)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)


def ensure_contrast(color: str, background: str, minimum: float = 4.5) -> str:
    """Подмешивает к цвету чёрный/белый, пока контраст с фоном не станет читаемым."""
    color = normalize_color(color)
    background = normalize_color(background)
    if contrast_ratio(color, background) >= minimum:
        return color
    target = "#000000" if relative_luminance(background) > 0.5 else "#ffffff"
    # Ищем минимальную долю подмешивания, сохраняя исходный оттенок.
    best = target
    for step in range(1, 101):
        candidate = mix_color(color, target, step / 100)
        best = candidate
        if contrast_ratio(candidate, background) >= minimum:
            return candidate
    return best


@dataclass(frozen=True)
class Palette:
    """Все цвета интерфейса, выведенные из двух пользовательских цветов."""

    accent: str
    background: str
    dark: bool
    accent_text: str
    foreground: str
    muted: str
    panel: str
    bar_empty: str
    warning: str
    error: str


def build_palette(accent: str, background: str) -> Palette:
    """Строит контрастную палитру для тёмного или светлого фона."""
    accent = normalize_color(accent)
    background = normalize_color(background)
    dark = relative_luminance(background) < 0.5
    foreground = "#ffffff" if dark else "#000000"
    muted = mix_color(background, foreground, 0.56 if dark else 0.62)
    panel = mix_color(background, foreground, 0.08)
    bar_empty = mix_color(background, foreground, 0.23)
    # Акцент не перекрашивается на светлом фоне: он одинаков для текста,
    # элементов управления, cava и рамки. Меняются только фоновые/текстовые
    # цвета и цвета предупреждений/ошибок.
    accent_text = accent
    warning = ensure_contrast("#d7c81e" if dark else "#7a5d00", background, 4.5)
    error = ensure_contrast("#ff4d4d" if dark else "#b00020", background, 4.5)
    return Palette(
        accent=accent,
        background=background,
        dark=dark,
        accent_text=accent_text,
        foreground=foreground,
        muted=muted,
        panel=panel,
        bar_empty=bar_empty,
        warning=warning,
        error=error,
    )


DEFAULT_PALETTE = build_palette(DEFAULT_ACCENT, DEFAULT_BACKGROUND)


def build_theme(palette: Palette) -> Theme:
    """Собирает тему Textual с точными цветами палитры в переменных."""
    return Theme(
        name=THEME_NAME,
        dark=palette.dark,
        primary=palette.accent_text,
        secondary=palette.accent_text,
        accent=palette.accent_text,
        success=palette.accent_text,
        warning=palette.warning,
        error=palette.error,
        foreground=palette.foreground,
        background=palette.background,
        surface=palette.background,
        panel=palette.panel,
        variables={
            "player-accent": palette.accent_text,
            "player-accent-raw": palette.accent,
            "player-fg": palette.foreground,
            "player-muted": palette.muted,
            "player-panel": palette.panel,
            "player-bg": palette.background,
            "player-bar-empty": palette.bar_empty,
            # Стандартные виджеты Textual (Footer, Input, Switch, кнопки).
            "text-muted": palette.muted,
            "text-accent": palette.accent_text,
            "text-primary": palette.accent_text,
            "text-secondary": palette.accent_text,
            "text-success": palette.accent_text,
            "border": palette.muted,
            "border-blurred": palette.bar_empty,
            "footer-background": palette.panel,
            "footer-foreground": palette.foreground,
            "footer-description-background": palette.panel,
            "footer-description-foreground": palette.muted,
            "footer-key-background": palette.panel,
            "footer-key-foreground": palette.accent_text,
            "footer-item-background": palette.panel,
            "scrollbar": palette.muted,
            "scrollbar-hover": palette.accent_text,
            "scrollbar-active": palette.accent_text,
            "scrollbar-background": palette.background,
            "scrollbar-background-hover": palette.background,
            "scrollbar-background-active": palette.background,
            "scrollbar-corner-color": palette.background,
            "input-cursor-background": palette.foreground,
            "input-cursor-foreground": palette.background,
            "input-selection-background": palette.accent_text,
            "input-selection-foreground": palette.background,
        },
    )


BRATTY = build_theme(DEFAULT_PALETTE)
