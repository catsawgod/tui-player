"""Визуализатор cava: raw-поток и рендер градиентных баров."""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from rich.text import Text
from textual.widgets import Static

from .subprocess_env import external_env
from .themes import LIME, mix_color

# Градиент только в нижней половине: фон снизу → акцент к середине.
# BAR_LOW/BAR_HIGH — запасные цвета по умолчанию вне приложения.
BAR_LOW = "#000000"
BAR_HIGH = LIME
CAVA_BARS = 64
CAVA_FRAMERATE = 30
CAVA_BAR_WIDTH = 2
CAVA_GAP = 1
# Даже тихий столбик остаётся низкой полоской, а не исчезает с экрана.
MIN_BAR_CELLS = 0.5

PARTIALS = "▁▂▃▄▅▆▇█"

CONFIG_TEMPLATE = """\
[general]
bars = {bars}
framerate = {framerate}

[input]
method = pulse
source = auto

[output]
method = raw
raw_target = /dev/stdout
data_format = ascii
ascii_max_range = 100
bar_delimiter = 59
frame_delimiter = 10
channels = mono
"""


def enabled() -> bool:
    """Cava есть в системе и не отключена переменной окружения."""
    if os.environ.get("TUI_PLAYER_NO_CAVA"):
        return False
    return shutil.which("cava") is not None


def gradient_color(
    t: float,
    accent: str | None = None,
    background: str | None = None,
) -> str:
    """Цвет на высоте t (0 — низ): от фона к акценту, выше середины — акцент."""
    return mix_color(
        background or BAR_LOW,
        accent or BAR_HIGH,
        min(1.0, max(0.0, t) * 2.0),
    )


def bar_layout(width: int) -> tuple[int, int]:
    """Шаг (ширина столбика + зазор) и число колонок по ширине панели."""
    if width <= 0:
        return CAVA_BAR_WIDTH + CAVA_GAP, 0
    pitch = CAVA_BAR_WIDTH + CAVA_GAP
    slots = max(1, (width + CAVA_GAP) // pitch)
    return pitch, slots


def resample(values: list[float], count: int) -> list[float]:
    """Приводит произвольное число полос cava к нужному числу колонок."""
    if count <= 0:
        return []
    if not values:
        return [0.0] * count
    total = len(values)
    result: list[float] = []
    for index in range(count):
        start = index * total // count
        end = max(start + 1, (index + 1) * total // count)
        chunk = values[start:end]
        result.append(max(chunk) if chunk else 0.0)
    return result


def render_bars(
    values: list[float],
    width: int,
    height: int,
    *,
    accent: str | None = None,
    background: str | None = None,
) -> Text:
    """Рисует вертикальные бары; градиент считается внутри каждого столбика."""
    if width <= 0 or height <= 0:
        return Text("")

    pitch, slots = bar_layout(width)
    levels = resample(values, slots)
    live = bool(values)

    text = Text()
    for row in range(height):
        bottom_row = height - 1 - row
        row_text = Text()
        used = 0

        for index, raw in enumerate(levels):
            level = max(0.0, min(1.0, float(raw)))
            if live:
                cells = min(float(height), max(level * height, MIN_BAR_CELLS))
            else:
                cells = 0.0
            full = int(cells)
            fraction = cells - full

            if cells > 0 and bottom_row < full:
                char = "█"
                color_t = (bottom_row + 0.5) / cells
            elif cells > 0 and bottom_row == full and fraction >= 0.05:
                char = PARTIALS[min(7, max(0, int(fraction * 8) - 1))]
                color_t = (bottom_row + 0.5) / cells
            else:
                char = " "
                color_t = 0.0

            if char == " ":
                row_text.append(" " * CAVA_BAR_WIDTH)
            else:
                color = gradient_color(color_t, accent, background)
                row_text.append(
                    char * CAVA_BAR_WIDTH, style=f"bold {color}"
                )
            used += CAVA_BAR_WIDTH
            if index != slots - 1:
                row_text.append(" " * CAVA_GAP)
                used += CAVA_GAP

        if used < width:
            row_text.append(" " * (width - used))
        row_text.truncate(width, overflow="crop")

        if row:
            text.append("\n")
        text.append_text(row_text)
    return text

class CavaStream:
    """Фоновый процесс cava, отдающий по строке на кадр."""

    def __init__(self, bars: int = CAVA_BARS) -> None:
        self.bars_count = bars
        self.bars: list[float] = []
        self.on_frame: Callable[[list[float]], None] | None = None
        self._proc: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task | None = None
        self._config: Path | None = None

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    def _write_config(self) -> Path:
        runtime = Path(
            os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())
        )
        runtime.mkdir(parents=True, exist_ok=True)
        path = runtime / f"tui-player-cava-{os.getuid()}.conf"
        path.write_text(
            CONFIG_TEMPLATE.format(
                bars=self.bars_count, framerate=CAVA_FRAMERATE
            ),
            encoding="utf-8",
        )
        return path

    async def start(self) -> None:
        if self.running or not enabled():
            return
        try:
            self._config = self._write_config()
            self._proc = await asyncio.create_subprocess_exec(
                "cava",
                "-p",
                str(self._config),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                env=external_env(),
            )
        except (OSError, RuntimeError):
            self._proc = None
            return
        self._task = asyncio.create_task(self._read(self._proc))

    async def _read(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stdout is not None
        try:
            while True:
                raw = await proc.stdout.readline()
                if not raw:
                    break
                values: list[float] = []
                for part in raw.decode("utf-8", "ignore").strip().split(";"):
                    if not part:
                        continue
                    try:
                        values.append(max(0.0, min(1.0, float(part) / 100.0)))
                    except ValueError:
                        continue
                self.bars = values
                if self.on_frame is not None:
                    self.on_frame(values)
        except asyncio.CancelledError:
            raise
        finally:
            self.bars = []
            if self.on_frame is not None:
                self.on_frame([])

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

        proc, self._proc = self._proc, None
        if proc is not None and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()

        self.bars = []
        if self.on_frame is not None:
            self.on_frame([])


class CavaView(Static):
    """Панель визуализатора; сама запускает и останавливает cava."""

    def __init__(self, id: str = "wide-cava") -> None:
        super().__init__(id=id)
        self.stream = CavaStream()
        self.stream.on_frame = self._on_frame
        self.accent: str | None = None
        self.background: str | None = None
        self._active = False
        self._sync_task: asyncio.Task | None = None
        self._listeners: list[Callable[[list[float]], None]] = []

    def set_palette(
        self, accent: str | None, background: str | None
    ) -> None:
        """Задаёт цвет фона (низ градиента) и акцент (середина и верх)."""
        self.accent = accent
        self.background = background
        self.refresh()

    def add_listener(self, callback: Callable[[list[float]], None]) -> None:
        """Дополнительный потребитель кадров (например, рамка-визуализатор)."""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def _on_frame(self, values: list[float]) -> None:
        self.refresh()
        for callback in list(self._listeners):
            try:
                callback(values)
            except Exception:
                pass

    def set_active(self, active: bool) -> None:
        if active == self._active:
            return
        self._active = active
        self._sync_task = asyncio.create_task(self._sync())

    async def _sync(self) -> None:
        # Быстрое переключение не должно оставлять процесс в неверном состоянии.
        while True:
            target = self._active
            if target:
                await self.stream.start()
            else:
                await self.stream.stop()
            if target == self._active:
                return

    async def stop(self) -> None:
        self._active = False
        if self._sync_task is not None and not self._sync_task.done():
            self._sync_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._sync_task
        await self.stream.stop()

    def render(self) -> Text:
        width, height = self.size.width, self.size.height
        if width <= 0 or height <= 0:
            return Text("")
        if not enabled():
            return Text("")
        return render_bars(
            self.stream.bars,
            width,
            height,
            accent=self.accent,
            background=self.background,
        )
