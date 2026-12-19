"""Textual-приложение: обычная вертикальная и широкая раскладки."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import textwrap
from bisect import bisect_right

from rich.align import Align
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingsMap
from textual.containers import Center, Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Footer, Input, Static, Switch

from . import artwork, config as app_config, lyrics, names
from .cava import CavaView
from .frame import FramePart
from .library import Track
from .lyrics import LyricLine
from .mpv import MpvError, MpvPlayer
from .subprocess_env import external_env
from .themes import (
    DEFAULT_PALETTE,
    Palette,
    build_palette,
    build_theme,
    mix_color,
    normalize_color,
)

try:  # настоящие пиксели через TGP/Sixel в поддерживаемых терминалах
    from textual_image.widget import Image as _CoverImage

    HAS_TEXTUAL_IMAGE = True
except Exception:  # pragma: no cover - зависит от окружения
    _CoverImage = None
    HAS_TEXTUAL_IMAGE = False

BAR_FULL = "━"
BAR_EMPTY = "─"
BAR_KNOB = "●"
# Обложка занимает заметную часть высоты, но оставляет место тексту.
COVER_MAX_HEIGHT = 26
COVER_MAX_HEIGHT_WIDE = 34
# Отступы, верхняя строка с шестерёнкой, альбом, прогресс и кнопки —
# всё, кроме обложки и имён.
CHROME_ROWS = 11

# Широкая раскладка включается только когда обеим колонкам хватает места.
WIDE_MIN_WIDTH = 100
WIDE_MIN_HEIGHT = 20
WIDE_MIN_ASPECT = 1.5
WIDE_LEFT_SHARE = 0.45

LYRICS_SEARCHING = "Searching lyrics…"
LYRICS_NONE = "No synced lyrics"
LYRICS_DEBOUNCE = 0.3
LYRICS_HINT = "L — search again"

# Previous в первые секунды трека переключает на предыдущий трек.
PREV_RESTART_SECONDS = 3.0
PLAY_ICON = "▶"
PAUSE_ICON = "⏸"
GEAR_ICON = "⚙"

# Порядок и подписи действий: из них строятся биндинги и футер.
BINDING_SPECS: list[tuple[str, str]] = [
    ("toggle_pause", "Play/Pause"),
    ("seek_back", "-5s"),
    ("seek_forward", "+5s"),
    ("seek_back_long", "-30s"),
    ("seek_forward_long", "+30s"),
    ("next_track", "Next"),
    ("prev_track", "Prev"),
    ("toggle_lyrics", "Lyrics"),
    ("toggle_frame", "Frame"),
    ("refresh_lyrics", "Reload lyrics"),
    ("open_settings", "Settings"),
    ("quit", "Quit"),
]


def build_bindings(keys: dict[str, str]) -> BindingsMap:
    """Собирает карту биндингов Textual из action → key."""
    return BindingsMap(
        [
            Binding(keys[action], action, description)
            for action, description in BINDING_SPECS
        ]
    )


def widget_palette(widget: Static) -> Palette:
    """Текущая палитра приложения (или палитра по умолчанию вне приложения)."""
    try:
        return widget.app.palette
    except Exception:
        return DEFAULT_PALETTE


def is_wide_layout(width: int, height: int) -> bool:
    """Достаточно ли места для двух колонок."""
    return (
        width >= WIDE_MIN_WIDTH
        and height >= WIDE_MIN_HEIGHT
        and width >= height * WIDE_MIN_ASPECT
    )


def format_time(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        seconds = 0
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def bar_geometry(
    width: int, position: float, duration: float
) -> tuple[int, int, str, str]:
    """Общая геометрия полосы: отступ, ширина бара и подписи времени."""
    left = format_time(position)
    right = format_time(duration)
    start = len(left) + 1
    bar_width = max(1, width - len(left) - len(right) - 2)
    return start, bar_width, left, right


class ViuCover(Static):
    """Запасной рендер обложки ANSI-блоками, если textual-image недоступен."""

    def __init__(self, id: str = "cover") -> None:
        super().__init__(id=id)
        self._cover_path = None

    def set_cover(self, path) -> None:
        self._cover_path = path
        self.refresh()

    def render(self) -> Text | Align:
        width, height = self.size.width, self.size.height
        if width < 4 or height < 2:
            return Text("")
        if self._cover_path is None:
            return Align.center(Text("♪", style="dim"), vertical="middle")
        image = artwork.render_ansi(self._cover_path, width, height)
        if image is None:
            return Align.center(Text("no cover", style="dim"), vertical="middle")
        return image


class NamesArt(Static):
    """Крупная строка «ТРЕК - ИСПОЛНИТЕЛЬ»: трек белый, исполнитель серый."""

    def __init__(self) -> None:
        super().__init__(id="names")
        self.track = ""
        self.artist = ""

    def set_track(self, track: str, artist: str) -> None:
        self.track = track
        self.artist = artist
        self.refresh()

    def render(self) -> Text:
        if self.size.width <= 0:
            return Text("")
        palette = widget_palette(self)
        return names.names_text(
            self.track,
            self.artist,
            self.size.width,
            track_color=palette.foreground,
            artist_color=palette.muted,
        )


class LyricsView(Static):
    """Экран синхронизированной лирики: текущая строка по центру."""

    def __init__(self, *, id: str = "lyrics", align: str = "center") -> None:
        super().__init__(id=id)
        self._align = align
        self._lines: list[LyricLine] = []
        self._times: tuple[float, ...] = ()
        self._status = ""
        self._position = 0.0
        self._current = -1

    def set_lines(self, lines: list[LyricLine], status: str = "") -> None:
        self._lines = list(lines)
        self._times = tuple(line.time for line in self._lines)
        self._status = status
        self._current = self._index_at(self._position)
        self.refresh()

    def set_status(self, status: str) -> None:
        if status != self._status:
            self._status = status
            self.refresh()

    def set_position(self, position: float | None) -> None:
        self._position = max(0.0, float(position or 0))
        current = self._index_at(self._position)
        if current != self._current:
            self._current = current
            self.refresh()

    def _index_at(self, position: float) -> int:
        if not self._times:
            return -1
        index = bisect_right(self._times, position + 1e-6) - 1
        return index if index >= 0 else -1

    def _wrap_line(self, text: str, width: int) -> list[str]:
        if not text:
            return [""]
        parts = textwrap.wrap(
            text,
            width=max(1, width),
            break_long_words=True,
            break_on_hyphens=False,
        )
        return parts or [""]

    def _truncate(self, text: str, width: int) -> str:
        if width <= 0 or not text:
            return ""
        if len(text) <= width:
            return text
        return "…" if width == 1 else text[: width - 1] + "…"

    def _fade_color(self, row: int, height: int, palette: Palette) -> str:
        """Строки ниже текущей затухают к низу панели и сливаются с фоном."""
        t = max(0.0, min(1.0, (row - 1) / max(1, height - 2)))
        return mix_color(palette.muted, palette.background, t)

    def render(self) -> Text | Align:
        width, height = self.size.width, self.size.height
        if width <= 0 or height <= 0:
            return Text("")

        if not self._lines:
            if not self._status:
                return Text("")
            message = self._status
            if self._status == LYRICS_NONE:
                message = f"{LYRICS_NONE}\n{LYRICS_HINT}"
            palette = widget_palette(self)
            if self._align == "right":
                return Align.right(
                    Text(message, style=palette.muted), vertical="middle"
                )
            return Align.center(
                Text(message, style=palette.muted), vertical="middle"
            )

        # Верхнее выравнивание: строка 1 — предыдущая, строка 2 — текущая.
        entries: list[tuple[str, str]] = []
        current = self._current
        if current >= 0:
            previous = ""
            if current - 1 >= 0:
                previous = self._truncate(self._lines[current - 1].text, width)
            entries.append(("previous", previous))
            for part in self._wrap_line(self._lines[current].text, width):
                entries.append(("current", part))
            start = current + 1
        else:
            entries.append(("blank", ""))
            start = 0

        for index in range(start, len(self._lines)):
            if len(entries) >= height:
                break
            for part in self._wrap_line(self._lines[index].text, width):
                if len(entries) >= height:
                    break
                entries.append(("next", part))

        entries = entries[:height]
        palette = widget_palette(self)
        text = Text()
        for row, (kind, content) in enumerate(entries):
            if row:
                text.append("\n")
            if not content:
                continue
            if self._align == "right":
                padding = max(0, width - len(content))
                if padding:
                    text.append(" " * padding)
            if kind == "current":
                style = f"bold {palette.accent_text}"
            elif kind == "previous":
                style = palette.muted
            elif kind == "blank":
                style = ""
            else:
                style = self._fade_color(row, height, palette)
            text.append(content, style=style)
        return text


def metadata_entries(
    title: str, artist: str, album: str, width: int
) -> list[tuple[str, str]]:
    """Строки «Song: …» с переносом и выравниванием продолжений."""
    entries: list[tuple[str, str]] = []
    for label, value in (
        ("Song", title),
        ("Artist", artist),
        ("Album", album),
    ):
        prefix = f"{label}: "
        lines = textwrap.wrap(
            value or "—",
            width=max(width, len(prefix) + 1),
            initial_indent=prefix,
            subsequent_indent="",
            break_long_words=True,
            break_on_hyphens=False,
        ) or [prefix]
        for line in lines:
            if line.startswith(prefix):
                entries.append((prefix, line[len(prefix) :]))
            else:
                entries.append(("", line))
    return entries


def metadata_height(title: str, artist: str, album: str, width: int) -> int:
    return len(metadata_entries(title, artist, album, width))


class MetadataView(Static):
    """Левая колонка широкой раскладки: Song / Artist / Album."""

    def __init__(self) -> None:
        super().__init__(id="wide-meta")
        self.title = ""
        self.artist = ""
        self.album = ""

    def set_track(self, title: str, artist: str, album: str) -> None:
        self.title = title
        self.artist = artist
        self.album = album
        self.refresh()

    def render(self) -> Text:
        width = self.size.width
        if width <= 0:
            return Text("")
        palette = widget_palette(self)
        text = Text()
        for index, (prefix, value) in enumerate(
            metadata_entries(self.title, self.artist, self.album, width)
        ):
            if index:
                text.append("\n")
            text.append(prefix, style=f"bold {palette.foreground}")
            text.append(value, style=palette.muted)
        return text


class WideProgress(Static):
    """Полоса без времени: время стоит отдельными виджетами по краям."""

    def __init__(self) -> None:
        super().__init__(id="wide-progress")
        self.position = 0.0
        self.duration = 0.0

    def set(self, position: float | None, duration: float | None) -> None:
        self.position = float(position or 0)
        self.duration = float(duration or 0)
        self.refresh()

    def render(self) -> Text:
        width = self.size.width
        if width <= 0:
            return Text("")
        ratio = 0.0 if self.duration <= 0 else min(1.0, self.position / self.duration)
        filled = min(int(ratio * width), max(0, width - 1))
        palette = widget_palette(self)
        text = Text()
        text.append(BAR_FULL * filled, style=f"bold {palette.foreground}")
        text.append(BAR_KNOB, style=f"bold {palette.accent_text}")
        text.append(
            BAR_EMPTY * max(0, width - filled - 1),
            style=palette.bar_empty,
        )
        return text

    async def on_click(self, event: events.Click) -> None:
        event.stop()
        width = self.size.width
        if width <= 0 or self.duration <= 0:
            return
        await self.app.seek_to_fraction(event.x / width)


class ProgressLine(Static):
    """Полоса прогресса с временем по краям; клик перематывает."""

    def __init__(self) -> None:
        super().__init__(id="progress")
        self.position = 0.0
        self.duration = 0.0

    def set(self, position: float | None, duration: float | None) -> None:
        self.position = float(position or 0)
        self.duration = float(duration or 0)
        self.refresh()

    def render(self) -> Text:
        width = self.size.width
        if width <= 0:
            return Text("")

        _, bar_width, left, right = bar_geometry(width, self.position, self.duration)
        ratio = 0.0 if self.duration <= 0 else min(1.0, self.position / self.duration)
        filled = min(int(ratio * bar_width), bar_width)

        palette = widget_palette(self)
        text = Text()
        text.append(left + " ", style=f"bold {palette.foreground}")
        text.append(BAR_FULL * filled, style=f"bold {palette.accent_text}")
        text.append(BAR_KNOB, style=f"bold {palette.accent_text}")
        text.append(
            BAR_EMPTY * max(0, bar_width - filled - 1),
            style=palette.bar_empty,
        )
        text.append(" " + right, style=f"bold {palette.foreground}")
        return text

    async def on_click(self, event: events.Click) -> None:
        event.stop()
        width = self.size.width
        if width <= 0 or self.duration <= 0:
            return
        start, bar_width, _, _ = bar_geometry(width, self.position, self.duration)
        fraction = (event.x - start) / max(1, bar_width)
        fraction = max(0.0, min(1.0, fraction))
        await self.app.seek_to_fraction(fraction)


class ColorInput(Input):
    """Поле цвета с нестираемым ведущим символом #."""

    PREFIX = "#"

    def _watch_value(self, value: str) -> None:
        if not value.startswith(self.PREFIX):
            self.value = self.PREFIX + value
            return
        super()._watch_value(value)

    def validate_selection(self, selection):
        start, end = selection
        lower = 1 if self.value.startswith(self.PREFIX) else 0
        length = len(self.value)
        return selection.__class__(
            max(lower, min(start, length)),
            max(lower, min(end, length)),
        )

    def replace(self, text: str, start: int, end: int) -> None:
        value = self.value
        original_start, original_end = sorted((start, end))
        start = max(0, original_start)
        end = min(len(value), max(0, original_end))
        # Любая правка, задевающая индекс 0, оставляет решётку на месте.
        if start < 1:
            if end <= 0:
                start = end = 1
            else:
                start = 1
                if original_start <= 0 and text.startswith(self.PREFIX):
                    text = text[len(self.PREFIX) :]
        elif start == 1 and end == 1 and text.startswith(self.PREFIX):
            # Вставка/ввод полного кода сразу после решётки не дублирует её.
            text = text[len(self.PREFIX) :]
        super().replace(text, start, end)

    def clear(self) -> None:
        self.value = self.PREFIX


class SettingsScreen(ModalScreen[None]):
    """Модальное окно настроек: цвета темы, футер и keys.toml."""

    DEFAULT_CSS = """
    SettingsScreen {
        align: center middle;
        background: $player-bg 70%;
    }

    #settings-dialog {
        width: 68;
        height: auto;
        max-height: 96%;
        padding: 1 2;
        background: $player-panel;
        border: round $player-accent;
    }

    #settings-title {
        height: 1;
        color: $player-accent;
        text-style: bold;
        margin-bottom: 1;
    }

    .settings-row {
        height: 1;
        width: 1fr;
        layout: horizontal;
        margin-bottom: 1;
    }

    .setting-label {
        width: 14;
        height: 1;
        color: $player-fg;
    }

    .settings-row Input {
        width: 1fr;
        height: 1;
        padding: 0 1;
        background: $player-bg;
        color: $player-fg;
    }

    .settings-row Input:focus {
        background: $player-panel;
        color: $player-fg;
    }

    .settings-row Switch {
        width: auto;
        height: 1;
        padding: 0;
        border: none;
        background: transparent;
    }

    .settings-row Switch > .switch--slider {
        color: $player-muted;
        background: $player-bg;
    }

    .settings-row Switch.-on > .switch--slider {
        color: $player-accent;
    }

    #settings-open-keys {
        width: 1fr;
        height: 3;
        min-width: 0;
        margin-bottom: 1;
    }

    #settings-status {
        height: 1;
        color: $player-muted;
        margin-bottom: 1;
    }

    #settings-status.-error {
        color: $error;
        text-style: bold;
    }

    #settings-buttons {
        height: 3;
        layout: horizontal;
    }

    #settings-buttons Button {
        width: 1fr;
        min-width: 0;
        height: 3;
        margin: 0 1;
    }

    #settings-apply {
        margin-left: 0;
    }

    #settings-close {
        margin-right: 0;
    }

    #settings-dialog Button {
        background: $player-bg;
        color: $player-fg;
        border: tall $player-muted;
    }

    #settings-dialog Button:hover,
    #settings-dialog Button:focus {
        border: tall $player-accent;
        color: $player-accent;
        background: $player-bg;
    }

    #settings-dialog Button.-primary {
        color: $player-accent;
        border: tall $player-accent;
    }
    """

    BINDINGS = [Binding("escape", "close_settings", show=False)]

    def __init__(self, accent: str, background: str, footer: bool) -> None:
        super().__init__()
        self._accent = accent
        self._background = background
        self._footer = bool(footer)
        self._syncing = False

    def compose(self) -> ComposeResult:
        with Vertical(id="settings-dialog"):
            yield Static("Settings", id="settings-title")
            with Horizontal(classes="settings-row"):
                yield Static("Accent color", classes="setting-label")
                yield ColorInput(
                    self._accent,
                    placeholder="#b4dd1e",
                    compact=True,
                    id="settings-accent",
                )
            with Horizontal(classes="settings-row"):
                yield Static("Background", classes="setting-label")
                yield ColorInput(
                    self._background,
                    placeholder="#000000",
                    compact=True,
                    id="settings-background",
                )
            with Horizontal(classes="settings-row"):
                yield Static("Footer", classes="setting-label")
                yield Switch(
                    value=self._footer,
                    animate=False,
                    id="settings-footer",
                )
            yield Button("Open keys.toml", id="settings-open-keys")
            yield Static("", id="settings-status")
            with Horizontal(id="settings-buttons"):
                yield Button("Apply", id="settings-apply", variant="primary")
                yield Button("Close", id="settings-close")

    def on_mount(self) -> None:
        self.query_one("#settings-accent", Input).focus()

    def action_close_settings(self) -> None:
        self.dismiss()

    def _set_status(self, message: str, *, error: bool = False) -> None:
        try:
            status = self.query_one("#settings-status", Static)
            status.update(message)
            status.set_class(error, "-error")
        except Exception:
            pass

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if event.switch.id != "settings-footer" or self._syncing:
            return
        app = self.app
        if not isinstance(app, PlayerApp):
            return
        warnings = app.set_footer_enabled(event.value, save=True)
        message = "Footer enabled" if event.value else "Footer disabled"
        if warnings:
            message += " (" + "; ".join(warnings) + ")"
        self._set_status(message, error=bool(warnings))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "settings-close":
            self.dismiss()
            return
        app = self.app
        if not isinstance(app, PlayerApp):
            return
        if button_id == "settings-open-keys":
            ok, message = app.open_keys_file()
            self._set_status(message, error=not ok)
            return
        if button_id == "settings-apply":
            accent = self.query_one("#settings-accent", Input).value
            background = self.query_one("#settings-background", Input).value
            try:
                warnings = app.apply_settings(accent, background)
            except ValueError as error:
                self._set_status(str(error), error=True)
                return
            self.query_one("#settings-accent", Input).value = (
                app.app_config.accent
            )
            self.query_one("#settings-background", Input).value = (
                app.app_config.background
            )
            self._syncing = True
            try:
                self.query_one("#settings-footer", Switch).value = (
                    app.app_config.footer
                )
            finally:
                self._syncing = False
            message = "Applied: theme, footer and keys.toml reloaded"
            if warnings:
                message += " — " + "; ".join(warnings)
            self._set_status(message, error=False)


class GlyphButton(Static):
    """Кликабельная кнопка управления (глиф или текст)."""

    def __init__(self, glyph: str, method: str, id: str) -> None:
        super().__init__(glyph, id=id)
        self._method = method

    def set_label(self, label: str) -> None:
        self.update(label)

    async def on_click(self, event: events.Click) -> None:
        event.stop()
        await getattr(self.app, self._method)()


class TransportBar(Horizontal):
    """Кнопки ⏮ play/pause ⏭ под строкой воспроизведения."""

    def __init__(self) -> None:
        super().__init__(
            GlyphButton("⏮", "action_prev_track", "btn-prev"),
            GlyphButton(PLAY_ICON, "action_toggle_pause", "btn-play"),
            GlyphButton("⏭", "action_next_track", "btn-next"),
            id="transport",
        )


class PlayerScreen(Screen):
    """Экран ловит resize: до App событие изменения размера не доходит."""

    def on_resize(self, event: events.Resize) -> None:
        app = self.app
        if isinstance(app, PlayerApp):
            app._apply_layout()


class PlayerApp(App):
    """Минимальный аудиоплеер: обложка сверху, имена, прогресс, кнопки."""

    CSS = """
    Screen {
        background: $player-bg;
        color: $player-fg;
        layout: vertical;
    }

    Footer {
        height: 1;
        background: $player-panel;
        color: $player-fg;
    }

    #frame-top,
    #frame-bottom {
        display: none;
        width: 1fr;
        height: 1;
    }

    #frame-middle {
        width: 1fr;
        height: 1fr;
        layout: horizontal;
    }

    #frame-left,
    #frame-right {
        display: none;
        width: 1;
        height: 1fr;
    }

    #main {
        layout: vertical;
        width: 1fr;
        height: 1fr;
        padding: 1 2;
    }

    #standard-view {
        width: 1fr;
        height: 1fr;
        layout: vertical;
    }

    #standard-top {
        width: 1fr;
        height: 1;
        layout: horizontal;
        align-horizontal: right;
    }

    #wide-view {
        display: none;
        width: 1fr;
        height: 1fr;
        layout: vertical;
    }

    #wide-top {
        width: 1fr;
        height: 1;
        layout: horizontal;
    }

    #wide-top GlyphButton {
        padding: 0 1;
    }

    #wide-elapsed,
    #wide-total {
        width: auto;
        height: 1;
        padding: 0 1;
        color: $player-fg;
        text-style: bold;
    }

    #wide-progress {
        width: 1fr;
        height: 1;
        margin: 0 1;
    }

    #wide-body {
        width: 1fr;
        height: 1fr;
        layout: horizontal;
        margin-top: 1;
    }

    #wide-left {
        width: auto;
        height: 1fr;
        layout: vertical;
    }

    #wide-cover {
        margin-bottom: 1;
        content-align: center middle;
        overflow: hidden;
    }

    #wide-meta {
        width: 1fr;
        height: auto;
        padding: 0 1;
    }

    #wide-right {
        width: 1fr;
        height: 1fr;
        margin-left: 4;
        padding: 0 1;
    }

    #wide-lyrics,
    #wide-cava {
        width: 1fr;
        height: 1fr;
    }

    /* align-horizontal в #main не поможет: bounding box его детей занимает всю
       ширину из-за строк с width: 1fr. Поэтому обложку и прогресс центрируем
       в отдельных контейнерах, где bounding box — только сам виджет. */
    #cover-row,
    #progress-row {
        width: 1fr;
        height: auto;
        align-horizontal: center;
    }

    #cover {
        margin-bottom: 1;
        content-align: center middle;
        overflow: hidden;
    }

    #names {
        width: 1fr;
        height: auto;
        text-align: center;
        padding: 0 1;
    }

    #album {
        width: 1fr;
        height: auto;
        text-align: center;
        color: $player-muted;
        text-style: bold;
        margin-top: 1;
        margin-bottom: 1;
    }

    #lyrics {
        display: none;
        width: 1fr;
        height: 1fr;
        text-align: center;
        padding: 0 1;
    }

    #progress {
        height: 1;
        margin-top: 1;
    }

    #transport {
        width: 1fr;
        height: 1;
        margin-top: 1;
        align-horizontal: center;
    }

    GlyphButton {
        width: auto;
        padding: 0 2;
        color: $player-accent;
        text-style: bold;
    }

    GlyphButton:hover {
        background: $player-panel;
        color: $player-fg;
    }

    #btn-settings,
    #wide-btn-settings {
        color: $player-muted;
        padding: 0 1;
    }

    #btn-settings:hover,
    #wide-btn-settings:hover {
        color: $player-fg;
        background: $player-panel;
    }
    """

    BINDINGS = [
        Binding(keys, action, description)
        for action, description in BINDING_SPECS
        for keys in (app_config.DEFAULT_KEYS[action],)
    ]

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Значения переменных CSS до активации темы (нужны при разборе CSS)."""
        palette = DEFAULT_PALETTE
        return {
            "player-accent": palette.accent_text,
            "player-accent-raw": palette.accent,
            "player-fg": palette.foreground,
            "player-muted": palette.muted,
            "player-panel": palette.panel,
            "player-bg": palette.background,
            "player-bar-empty": palette.bar_empty,
        }

    def __init__(self, tracks: list[Track], player: MpvPlayer | None = None) -> None:
        super().__init__()
        self.app_config, self._config_warnings = app_config.load_config()
        self.palette: Palette = build_palette(
            self.app_config.accent, self.app_config.background
        )
        self.register_theme(build_theme(self.palette))
        self.tracks = list(tracks)
        self.index = 0
        self.player = player or MpvPlayer()
        self._finished = False
        self._paused = True
        self._position = 0.0
        self._duration = 0.0
        self._closed = False
        self._lyrics_mode = False
        self._wide_mode = False
        self._wide_show_cava = False
        self._frame_enabled = False
        self._lyrics_generation = 0
        self._lyrics_task: asyncio.Task | None = None
        self._lyrics_lines: list[LyricLine] = []
        self._lyrics_status = ""
        self._lyrics_misses: set[str] = set()
        self._cava_view: CavaView | None = None
        keys, self._key_warnings = app_config.load_keys()
        self._bindings = build_bindings(keys)

    def compose(self) -> ComposeResult:
        yield FramePart("top", "frame-top")
        with Horizontal(id="frame-middle"):
            yield FramePart("left", "frame-left")
            with Vertical(id="main"):
                with Vertical(id="standard-view"):
                    with Horizontal(id="standard-top"):
                        yield GlyphButton(
                            GEAR_ICON, "action_open_settings", "btn-settings"
                        )
                    with Center(id="cover-row"):
                        if HAS_TEXTUAL_IMAGE:
                            yield _CoverImage(id="cover")
                        else:
                            yield ViuCover()
                    yield NamesArt()
                    yield Static(id="album")
                    yield LyricsView()
                    with Center(id="progress-row"):
                        yield ProgressLine()
                    yield TransportBar()
                with Vertical(id="wide-view"):
                    with Horizontal(id="wide-top"):
                        yield GlyphButton("⏮", "action_prev_track", "wide-btn-prev")
                        yield GlyphButton(PLAY_ICON, "action_toggle_pause", "wide-btn-play")
                        yield GlyphButton("⏭", "action_next_track", "wide-btn-next")
                        yield Static("00:00", id="wide-elapsed")
                        yield WideProgress()
                        yield Static("00:00", id="wide-total")
                        yield GlyphButton(
                            GEAR_ICON, "action_open_settings", "wide-btn-settings"
                        )
                    with Horizontal(id="wide-body"):
                        with Vertical(id="wide-left"):
                            if HAS_TEXTUAL_IMAGE:
                                yield _CoverImage(id="wide-cover")
                            else:
                                yield ViuCover(id="wide-cover")
                            yield MetadataView()
                        with Vertical(id="wide-right"):
                            yield LyricsView(id="wide-lyrics", align="right")
                            yield CavaView()

            yield FramePart("right", "frame-right")
        yield FramePart("bottom", "frame-bottom")
        yield Footer(id="footer", show_command_palette=False)

    def get_default_screen(self) -> Screen:
        return PlayerScreen(id="_default")

    async def on_mount(self) -> None:
        self.theme = "bratty"
        self._cava_view = self.query_one("#wide-cava", CavaView)
        self._cava_view.add_listener(self._on_cava_frame)
        self.query_one("#lyrics", LyricsView).display = False
        self.query_one("#footer", Footer).display = self.app_config.footer
        self._sync_palette_targets()
        self._apply_layout()

        warnings = self._config_warnings + self._key_warnings
        if warnings:
            self.notify(
                "\n".join(warnings),
                title="Configuration",
                severity="warning",
                timeout=8,
                markup=False,
            )

        try:
            await self.player.start()
        except MpvError as error:
            self._show_message(str(error), error.detail)
            return

        if not self.tracks:
            self._show_message(
                "No audio files found",
                "Pass a file or folder: player ~/Музыка",
            )
            return

        await self._load(0)
        self.set_interval(0.25, self._tick)

    def _sync_palette_targets(self) -> None:
        """Раздаёт текущий акцент визуализаторам и перерисовывает виджеты."""
        palette = self.palette
        for part in self.query(FramePart):
            part.set_palette(palette.accent, palette.background)
        if self._cava_view is not None:
            self._cava_view.set_palette(palette.accent, palette.background)
        for widget_type in (
            NamesArt,
            LyricsView,
            MetadataView,
            ProgressLine,
            WideProgress,
        ):
            for widget in self.query(widget_type):
                widget.refresh()

    def _save_config(self) -> list[str]:
        try:
            app_config.save_config(self.app_config)
        except (OSError, ValueError) as error:
            return [f"config.toml: {error}"]
        return []

    def _sync_footer(self) -> None:
        try:
            self.query_one("#footer", Footer).display = self.app_config.footer
        except Exception:
            pass
        if self.is_mounted:
            self._apply_layout()

    def _refresh_theme(self) -> None:
        self.palette = build_palette(
            self.app_config.accent, self.app_config.background
        )
        self.register_theme(build_theme(self.palette))
        if self.is_mounted:
            self._watch_theme(self.theme)
        self._sync_palette_targets()

    def reload_keys(self) -> list[str]:
        """Перечитывает keys.toml и заменяет биндинги без перезапуска."""
        keys, warnings = app_config.load_keys()
        self._bindings = build_bindings(keys)
        for screen in self.screen_stack:
            screen.refresh_bindings()
        return warnings

    def apply_settings(self, accent: str, background: str) -> list[str]:
        """Проверяет цвета, сохраняет config.toml, перечитывает ключи и тему."""
        accent = normalize_color(accent)
        background = normalize_color(background)
        warnings: list[str] = []
        # Футер перечитываем из config.toml (его мог изменить переключатель
        # или внешний редактор), а цвета берём из полей окна настроек.
        disk_config, config_warnings = app_config.load_config()
        warnings.extend(config_warnings)
        self.app_config = app_config.AppConfig(
            accent=accent,
            background=background,
            footer=disk_config.footer,
        )
        warnings.extend(self._save_config())
        warnings.extend(self.reload_keys())
        self._refresh_theme()
        self._sync_footer()
        return warnings

    def set_footer_enabled(self, enabled: bool, *, save: bool = True) -> list[str]:
        """Показывает/скрывает футер и (по умолчанию) сохраняет выбор."""
        self.app_config.footer = bool(enabled)
        warnings = self._save_config() if save else []
        self._sync_footer()
        return warnings

    def open_keys_file(self) -> tuple[bool, str]:
        """Создаёт keys.toml при необходимости и открывает системным приложением."""
        try:
            target = app_config.ensure_keys_file()
        except OSError as error:
            return False, f"keys.toml: {error}"
        opener = shutil.which("xdg-open")
        if opener is None:
            return False, "xdg-open not found: open keys.toml manually"
        try:
            subprocess.Popen(
                [opener, str(target)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                env=external_env(),
            )
        except OSError as error:
            return False, f"xdg-open: {error}"
        return True, f"Opened {target}"

    async def action_open_settings(self) -> None:
        if isinstance(self.screen, SettingsScreen):
            return
        self.push_screen(
            SettingsScreen(
                self.app_config.accent,
                self.app_config.background,
                self.app_config.footer,
            )
        )

    def _set_paused_state(self, paused: bool) -> None:
        paused = bool(paused)
        if self._paused == paused:
            return
        self._paused = paused
        label = PLAY_ICON if paused else PAUSE_ICON
        for selector in ("#btn-play", "#wide-btn-play"):
            try:
                self.query_one(selector, GlyphButton).set_label(label)
            except Exception:
                pass

    def _on_cava_frame(self, values: list[float]) -> None:
        if not self._frame_enabled:
            return
        for part in self.query(FramePart):
            part.set_levels(values)

    def _sync_frame(self, enabled: bool, width: int, height: int) -> None:
        parts = {part.side: part for part in self.query(FramePart)}
        if len(parts) != 4:
            return
        if not enabled:
            for part in parts.values():
                part.display = False
            return

        side_height = max(0, height - 2)
        total = max(1, 2 * width + 2 * side_height)
        offsets = (
            ("top", 0, False),
            ("right", width, False),
            ("bottom", width + side_height, True),
            ("left", width + side_height + width, True),
        )
        for side, offset, reverse in offsets:
            part = parts[side]
            part.display = True
            part.configure(offset=offset, total=total, reverse=reverse)

    def _sync_playback_views(self, position: float, duration: float) -> None:
        self._position = max(0.0, float(position or 0))
        self._duration = max(0.0, float(duration or 0))
        try:
            self.query_one(ProgressLine).set(self._position, self._duration)
            self.query_one(WideProgress).set(self._position, self._duration)
            self.query_one("#wide-elapsed", Static).update(
                format_time(self._position)
            )
            self.query_one("#wide-total", Static).update(
                format_time(self._duration)
            )
            for view in self.query(LyricsView):
                view.set_position(self._position)
        except Exception:
            pass

    def _show_message(self, title: str, subtitle: str = "") -> None:
        self.query_one(NamesArt).set_track(title, "")
        self.query_one("#album", Static).update(subtitle)
        self.query_one(MetadataView).set_track(title, "", subtitle)
        self._set_cover(None)
        self._lyrics_generation += 1
        self._set_paused_state(True)
        self._set_lyrics_state([], "")
        self._apply_layout()

    def _set_lyrics_state(self, lines: list[LyricLine], status: str) -> None:
        self._lyrics_lines = list(lines)
        self._lyrics_status = status
        try:
            for view in self.query(LyricsView):
                view.set_lines(self._lyrics_lines, status)
        except Exception:
            pass
        self._sync_right_pane()

    def _sync_view_visibility(self) -> None:
        try:
            self.query_one("#standard-view").display = not self._wide_mode
            self.query_one("#wide-view").display = self._wide_mode
        except Exception:
            pass

    def _sync_right_pane(self) -> None:
        """Лирика или cava в правой колонке; вне широкого режима cava спит."""
        try:
            cava_view = self.query_one("#wide-cava", CavaView)
            lyrics_view = self.query_one("#wide-lyrics", LyricsView)
        except Exception:
            return

        if not self._wide_mode:
            lyrics_view.display = True
            cava_view.display = False
            cava_view.set_active(self._frame_enabled)
            return

        has_lyrics = bool(self._lyrics_lines)
        searching = self._lyrics_status == LYRICS_SEARCHING
        show_cava = self._wide_show_cava or (not has_lyrics and not searching)
        lyrics_view.display = not show_cava
        cava_view.display = show_cava
        cava_view.set_active(show_cava or self._frame_enabled)

    def _apply_layout(self) -> None:
        raw_width, raw_height = self.size.width, self.size.height
        footer_rows = 1 if self.app_config.footer else 0
        available_height = max(1, raw_height - footer_rows)
        frame_on = (
            self._frame_enabled and raw_width >= 2 and available_height >= 2
        )
        width = max(1, raw_width - (2 if frame_on else 0))
        height = max(1, available_height - (2 if frame_on else 0))
        wide = is_wide_layout(width, height)
        if wide != self._wide_mode:
            self._wide_mode = wide
            if wide:
                self._lyrics_mode = False
                self._wide_show_cava = False
                self._apply_standard_lyrics_mode(False)
            self._sync_view_visibility()

        self._sync_frame(frame_on, raw_width, available_height)
        if wide:
            self._apply_wide_layout(width, height)
        else:
            self._apply_standard_layout(width, height)
        self._sync_right_pane()

    def _apply_standard_layout(self, width: int, height: int) -> None:
        names_lines = 1
        try:
            names_widget = self.query_one(NamesArt)
            rendered = names.names_text(
                names_widget.track, names_widget.artist, max(1, width - 4)
            )
            names_lines = max(1, len(rendered.plain.splitlines()))
        except Exception:
            pass

        cover_height = max(
            4,
            min(
                height - names_lines - CHROME_ROWS,
                width // 2 - 2,
                COVER_MAX_HEIGHT,
            ),
        )
        try:
            cover = self.query_one("#cover")
            cover.styles.width = cover_height * 2
            cover.styles.height = cover_height

            progress = self.query_one(ProgressLine)
            progress.styles.width = max(20, min(width - 8, 72))
        except Exception:
            pass

    def _apply_wide_layout(self, width: int, height: int) -> None:
        """Колонка обложки слева, лирика/cava справа, прогресс сверху."""
        content_width = max(1, width - 4)
        content_height = max(1, height - 2)
        # Верхняя строка и её отступ от тела.
        body_height = max(3, content_height - 2)
        left_cap = max(16, int(content_width * WIDE_LEFT_SHARE))

        try:
            meta = self.query_one(MetadataView)
        except Exception:
            return

        cover_height = max(
            4,
            min(body_height - 1, left_cap // 2, COVER_MAX_HEIGHT_WIDE),
        )
        cover_width = max(16, cover_height * 2)

        meta_lines = metadata_height(
            meta.title, meta.artist, meta.album, max(1, cover_width - 2)
        )
        cover_height = max(4, min(cover_height, body_height - meta_lines - 1))
        cover_width = min(cover_height * 2, left_cap, content_width - 26)
        cover_width = max(16, cover_width)
        cover_height = max(
            4,
            min(
                cover_width // 2,
                body_height
                - metadata_height(
                    meta.title,
                    meta.artist,
                    meta.album,
                    max(1, cover_width - 2),
                )
                - 1,
            ),
        )
        cover_width = cover_height * 2

        try:
            self.query_one("#wide-left").styles.width = cover_width
            cover = self.query_one("#wide-cover")
            cover.styles.width = cover_width
            cover.styles.height = cover_height
        except Exception:
            pass

    def _set_cover(self, path) -> None:
        if HAS_TEXTUAL_IMAGE:
            for selector in ("#cover", "#wide-cover"):
                try:
                    cover = self.query_one(selector, _CoverImage)
                    if path is None:
                        cover.display = False
                    else:
                        cover.image = path
                        cover.display = True
                except Exception:
                    pass
        else:
            try:
                for cover in self.query(ViuCover):
                    cover.set_cover(path)
            except Exception:
                pass

    async def _load(self, index: int) -> None:
        self.index = index
        track = self.tracks[index]
        self._finished = False
        self._wide_show_cava = False

        self.query_one(NamesArt).set_track(track.display_title, track.display_artist)
        self.query_one("#album", Static).update(track.album.upper())
        self.query_one(MetadataView).set_track(
            track.display_title, track.display_artist, track.album
        )
        self._set_cover(artwork.extract_cover(track.path))
        self._sync_playback_views(0.0, track.duration)
        self._begin_lyrics_lookup(track)
        self._apply_layout()

        try:
            await self.player.load(track.path)
            await self.player.set_pause(False)
        except (MpvError, asyncio.TimeoutError):
            pass
        else:
            self._set_paused_state(False)

    def _begin_lyrics_lookup(self, track: Track, *, refresh: bool = False) -> None:
        """Сбрасывает экран и запускает поиск в фоне, не задерживая mpv."""
        self._lyrics_generation += 1
        generation = self._lyrics_generation
        self._wide_show_cava = False

        if not lyrics.enabled():
            self._set_lyrics_state([], "")
            return

        key = lyrics.cache_key(track)
        if refresh:
            self._lyrics_misses.discard(key)
        elif key in self._lyrics_misses:
            self._set_lyrics_state([], LYRICS_NONE)
            return

        self._set_lyrics_state([], LYRICS_SEARCHING)
        self._lyrics_task = asyncio.create_task(
            self._lookup_lyrics(track, generation, refresh)
        )

    async def _lookup_lyrics(
        self, track: Track, generation: int, refresh: bool
    ) -> None:
        try:
            await asyncio.sleep(LYRICS_DEBOUNCE)
            if generation != self._lyrics_generation:
                return

            lines = await asyncio.to_thread(
                lyrics.load_lyrics, track, refresh=refresh
            )
            if generation != self._lyrics_generation:
                return

            key = lyrics.cache_key(track)
            if lines:
                self._lyrics_misses.discard(key)
                self._set_lyrics_state(lines, "")
            else:
                self._lyrics_misses.add(key)
                self._set_lyrics_state([], LYRICS_NONE)
            self._apply_layout()
        except asyncio.CancelledError:
            raise
        except Exception:
            if generation == self._lyrics_generation:
                self._set_lyrics_state([], LYRICS_NONE)

    async def _tick(self) -> None:
        if not self.tracks:
            return
        try:
            position = await self.player.try_get_property(
                "time-pos", self._position
            )
            duration = await self.player.try_get_property(
                "duration", self.tracks[self.index].duration
            )
            eof = await self.player.try_get_property("eof-reached", False)
            paused = await self.player.try_get_property("pause", self._paused)
        except Exception:
            return

        duration = float(duration or self.tracks[self.index].duration or 0)
        if eof:
            # Конец трека: останавливаемся здесь, без автоперехода.
            position = duration
            self._finished = True
            self._set_paused_state(True)
        else:
            if isinstance(paused, bool):
                self._set_paused_state(paused)
        self._sync_playback_views(float(position or 0), duration)

    async def _restart_current(self, *, play: bool) -> None:
        """Перезапуск текущего трека с нуля (после конца или по previous)."""
        if not self.tracks:
            return
        track = self.tracks[self.index]
        try:
            await self.player.load(track.path)
            await self.player.set_pause(not play)
        except (MpvError, asyncio.TimeoutError):
            return
        self._finished = False
        self._set_paused_state(not play)
        self._sync_playback_views(0.0, track.duration)

    async def _rewind_current(self) -> None:
        if not self.tracks:
            return
        try:
            await self.player.seek_absolute(0.0)
        except (MpvError, asyncio.TimeoutError):
            return
        self._finished = False
        duration = self._duration or self.tracks[self.index].duration
        self._sync_playback_views(0.0, duration)

    def _apply_standard_lyrics_mode(self, enabled: bool) -> None:
        self._lyrics_mode = enabled
        try:
            self.query_one("#lyrics", LyricsView).display = enabled
            self.query_one("#cover-row").display = not enabled
            self.query_one("#album").display = not enabled
        except Exception:
            pass

    def _set_lyrics_mode(self, enabled: bool) -> None:
        self._apply_standard_lyrics_mode(enabled)
        self._apply_layout()

    def action_toggle_lyrics(self) -> None:
        if not self.tracks or not lyrics.enabled():
            return
        if self._wide_mode:
            if not self._lyrics_lines:
                return
            self._wide_show_cava = not self._wide_show_cava
            self._sync_right_pane()
            return
        self._set_lyrics_mode(not self._lyrics_mode)

    def action_toggle_frame(self) -> None:
        self._frame_enabled = not self._frame_enabled
        self._apply_layout()
        if self._frame_enabled and self._cava_view is not None:
            self._on_cava_frame(self._cava_view.stream.bars)

    def action_refresh_lyrics(self) -> None:
        if not self.tracks or not lyrics.enabled():
            return
        self._wide_show_cava = False
        if not self._wide_mode:
            self._set_lyrics_mode(True)
        self._begin_lyrics_lookup(self.tracks[self.index], refresh=True)

    async def seek_to_fraction(self, fraction: float) -> None:
        if not self.tracks:
            return
        duration = self._duration or self.query_one(ProgressLine).duration or self.tracks[
            self.index
        ].duration
        if duration <= 0:
            return
        target = fraction * duration
        try:
            await self.player.seek_absolute(target)
        except (MpvError, asyncio.TimeoutError):
            return
        self._finished = False
        self._sync_playback_views(target, duration)

    async def action_toggle_pause(self) -> None:
        if not self.tracks:
            return
        if self._finished:
            await self._restart_current(play=True)
            return
        try:
            paused = await self.player.toggle_pause()
        except (MpvError, asyncio.TimeoutError):
            return
        self._set_paused_state(paused)

    async def action_seek_back(self) -> None:
        await self._seek(-5)

    async def action_seek_forward(self) -> None:
        await self._seek(5)

    async def action_seek_back_long(self) -> None:
        await self._seek(-30)

    async def action_seek_forward_long(self) -> None:
        await self._seek(30)

    async def _seek(self, seconds: float) -> None:
        if not self.tracks:
            return
        try:
            await self.player.seek(seconds)
        except (MpvError, asyncio.TimeoutError):
            pass

    async def action_next_track(self) -> None:
        if not self.tracks:
            return
        if self.index + 1 < len(self.tracks):
            await self._load(self.index + 1)

    async def action_prev_track(self) -> None:
        if not self.tracks:
            return
        position = self._position
        try:
            live = await self.player.try_get_property("time-pos", position)
        except Exception:
            live = position
        if isinstance(live, (int, float)):
            position = max(0.0, float(live))

        # Первое нажатие — в начало текущего трека; в начале — предыдущий.
        if self._finished or position > PREV_RESTART_SECONDS:
            if self._finished:
                await self._restart_current(play=False)
            else:
                await self._rewind_current()
            return

        if self.index > 0:
            await self._load(self.index - 1)
        elif position > 0:
            await self._rewind_current()

    async def action_quit(self) -> None:
        await self._stop_player()
        self.exit()

    async def _stop_player(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            await self.player.close()
        except Exception:
            pass

    async def on_unmount(self) -> None:
        if self._lyrics_task is not None and not self._lyrics_task.done():
            self._lyrics_task.cancel()
        if self._cava_view is not None:
            try:
                await self._cava_view.stop()
            except Exception:
                pass
            self._cava_view = None
        await self._stop_player()
