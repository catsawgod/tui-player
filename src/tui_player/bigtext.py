"""Крупный текст для заголовка и исполнителя.

В терминале нельзя менять размер шрифта, поэтому заголовок рисуется
ASCII-артом (pyfiglet) с авто-подгонкой под ширину, а исполнитель —
жирным верхним регистром с разрядкой.
"""

from __future__ import annotations

from functools import lru_cache

import pyfiglet
from rich.text import Text

# От самого крупного/широкого шрифта к самому компактному.
TITLE_FONTS = ("slant", "small", "mini")
ELLIPSIS = "…"
THIN_SPACE = "\u2009"


def _art(text: str, font: str) -> list[str]:
    """Рендерит строку шрифтом pyfiglet и убирает пустые поля."""
    # Большой width отключает перенос: длинный текст должен не «схлопываться»
    # в многострочный блок, а уходить в обрезку по ширине.
    raw = pyfiglet.Figlet(font=font, width=10000).renderText(text)
    lines = [line.rstrip() for line in raw.splitlines()]

    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return []

    margins = [len(line) - len(line.lstrip()) for line in lines if line.strip()]
    if margins:
        indent = min(margins)
        lines = [line[indent:] if line.strip() else "" for line in lines]
    return lines


def _width(lines: list[str]) -> int:
    return max((len(line) for line in lines), default=0)


@lru_cache(maxsize=128)
def _fit_title(text: str, width: int) -> str:
    if not text:
        return ""

    for font in TITLE_FONTS:
        lines = _art(text, font)
        if lines and _width(lines) <= width:
            return "\n".join(lines)

    # Длинный заголовок: пробуем самые компактные шрифты с обрезкой.
    for ratio in (0.8, 0.6, 0.45, 0.3, 0.2):
        cut = max(1, int(len(text) * ratio))
        candidate = text[:cut].rstrip() + ELLIPSIS
        lines = _art(candidate, "mini")
        if lines and _width(lines) <= width:
            return "\n".join(lines)

    return text[: max(1, width)]


def title_text(text: str, width: int) -> Text:
    """ASCII-арт заголовка либо сжатая строка, если места совсем нет."""
    if width <= 0:
        return Text("")
    return Text(_fit_title(text.strip(), width))


@lru_cache(maxsize=128)
def _spaced(text: str) -> str:
    return THIN_SPACE.join(text.upper())


def artist_text(text: str, width: int) -> Text:
    """Жирный верхний регистр с разрядкой; при нехватке места — обрезка."""
    text = text.strip()
    if not text or width <= 0:
        return Text("")

    spaced = _spaced(text)
    if len(spaced) <= width:
        return Text(spaced)

    plain = text.upper()
    if len(plain) <= width:
        return Text(plain)
    return Text(plain[: max(1, width - 1)] + ELLIPSIS)
