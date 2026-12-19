"""Рамка-визуализатор вокруг окна: узор меняет яркость под звук."""

from __future__ import annotations

from rich.text import Text
from textual.widgets import Static

from .themes import LIME, mix_color

# Крупный гармоничный узор: цветок, звёздочка, точка — и так по кругу.
FRAME_PATTERN = "✿·✦·❀·★·❁·✧·✺·❋·"
FRAME_DIM = "#000000"
FRAME_BRIGHT = LIME


def frame_color(
    level: float,
    accent: str | None = None,
    background: str | None = None,
) -> str:
    """Градация от цвета фона в тишине → акцент на пике."""
    t = max(0.0, min(1.0, float(level)))
    return mix_color(background or FRAME_DIM, accent or FRAME_BRIGHT, t)


def frame_char(position: int) -> str:
    return FRAME_PATTERN[position % len(FRAME_PATTERN)]


def render_frame_part(
    count: int,
    *,
    offset: int = 0,
    total: int = 1,
    reverse: bool = False,
    levels: list[float] | None = None,
    vertical: bool = False,
    accent: str | None = None,
    background: str | None = None,
) -> Text:
    """Рисует сторону рамки; позиции идут по периметру по часовой стрелке."""
    text = Text()
    if count <= 0:
        return text
    total = max(1, total)
    levels = levels or []

    for index in range(count):
        if vertical and index:
            text.append("\n")
        position = offset + (count - 1 - index if reverse else index)
        position %= total
        if levels:
            band = position * len(levels) // total
            level = levels[min(len(levels) - 1, band)]
        else:
            level = 0.0
        text.append(
            frame_char(position),
            style=f"bold {frame_color(level, accent, background)}",
        )
    return text


class FramePart(Static):
    """Одна сторона рамки; положение на периметре задаёт приложение."""

    def __init__(self, side: str, id: str) -> None:
        super().__init__(id=id)
        self.side = side
        self.vertical = side in ("left", "right")
        self._offset = 0
        self._total = 1
        self._reverse = False
        self._levels: list[float] = []
        self._accent: str | None = None
        self._background: str | None = None

    def configure(
        self, *, offset: int, total: int, reverse: bool = False
    ) -> None:
        self._offset = offset
        self._total = max(1, total)
        self._reverse = reverse
        self.refresh()

    def set_palette(
        self, accent: str | None, background: str | None
    ) -> None:
        self._accent = accent
        self._background = background
        self.refresh()

    def set_levels(self, levels: list[float]) -> None:
        self._levels = list(levels)
        if self.display:
            self.refresh()

    def render(self) -> Text:
        count = self.size.height if self.vertical else self.size.width
        return render_frame_part(
            count,
            offset=self._offset,
            total=self._total,
            reverse=self._reverse,
            levels=self._levels,
            vertical=self.vertical,
            accent=self._accent,
            background=self._background,
        )
