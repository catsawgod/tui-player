"""Textual-приложение: раскладка, горячие клавиши и обновление прогресса."""

from __future__ import annotations

import asyncio

from rich.align import Align
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Static

from . import artwork, bigtext
from .library import Track
from .mpv import MpvError, MpvPlayer
from .themes import BRATTY, LIME

BAR_FULL = "━"
BAR_EMPTY = "─"
BAR_KNOB = "●"
BAR_DIM = "#3a3a3a"

# Ниже этой ширины/высоты обложка стоит слева, выше — сверху по центру.
STACKED_MIN_WIDTH = 100
STACKED_MIN_HEIGHT = 30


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


class CoverArt(Static):
    """Рисует обложку ANSI-блоками (viu) под текущий размер виджета."""

    def __init__(self) -> None:
        super().__init__(id="cover")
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


class TitleArt(Static):
    """Крупный ASCII-арт заголовка."""

    def __init__(self) -> None:
        super().__init__(id="title")
        self.text = ""

    def set_text(self, text: str) -> None:
        self.text = text
        self.refresh()

    def render(self) -> Text:
        if self.size.width <= 0:
            return Text("")
        return bigtext.title_text(self.text, self.size.width)


class ArtistLine(Static):
    """Жирный верхний регистр с разрядкой."""

    def __init__(self) -> None:
        super().__init__(id="artist")
        self.text = ""

    def set_text(self, text: str) -> None:
        self.text = text
        self.refresh()

    def render(self) -> Text:
        if self.size.width <= 0:
            return Text("")
        return bigtext.artist_text(self.text, self.size.width)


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

        start, bar_width, left, right = bar_geometry(
            width, self.position, self.duration
        )
        del start  # нужен только для кликов
        ratio = 0.0 if self.duration <= 0 else min(1.0, self.position / self.duration)
        filled = min(int(ratio * bar_width), bar_width)

        text = Text()
        text.append(left + " ", style="bold")
        text.append(BAR_FULL * filled, style=f"bold {LIME}")
        text.append(BAR_KNOB, style=f"bold {LIME}")
        text.append(BAR_EMPTY * max(0, bar_width - filled - 1), style=BAR_DIM)
        text.append(" " + right, style="bold")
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


class GlyphButton(Static):
    """Кликабельный глиф управления."""

    def __init__(self, glyph: str, method: str, id: str) -> None:
        super().__init__(glyph, id=id)
        self._method = method

    async def on_click(self, event: events.Click) -> None:
        event.stop()
        await getattr(self.app, self._method)()


class TransportBar(Horizontal):
    """Глифы ⏮ ⏯ ⏭ под строкой воспроизведения."""

    def __init__(self) -> None:
        super().__init__(
            GlyphButton("⏮", "action_prev_track", "btn-prev"),
            GlyphButton("⏯", "action_toggle_pause", "btn-play"),
            GlyphButton("⏭", "action_next_track", "btn-next"),
            id="transport",
        )


class PlayerApp(App):
    """Минимальный аудиоплеер: обложка, теги, play/pause и перемотка."""

    CSS = """
    Screen {
        background: $background;
    }

    #main {
        layout: horizontal;
        height: 1fr;
        padding: 1 2;
    }

    #main.stacked {
        layout: vertical;
        align-horizontal: center;
    }

    #cover {
        width: 2fr;
        height: 1fr;
        content-align: center middle;
        overflow: hidden;
    }

    #main.stacked #cover {
        width: 60;
        height: 22;
        margin-bottom: 1;
    }

    #info {
        width: 3fr;
        height: 1fr;
        padding: 1 3;
    }

    #main.stacked #info {
        width: 1fr;
        height: auto;
        padding: 0 2;
    }

    #title {
        height: auto;
        color: $accent;
    }

    #artist {
        height: auto;
        color: $foreground;
        text-style: bold;
        margin-top: 1;
    }

    #album {
        height: auto;
        color: $text-muted;
        margin-top: 1;
        margin-bottom: 1;
    }

    #progress {
        height: 1;
        margin-top: 1;
    }

    #transport {
        height: 1;
        margin-top: 1;
        align-horizontal: center;
    }

    GlyphButton {
        width: auto;
        padding: 0 2;
        color: $accent;
        text-style: bold;
    }

    GlyphButton:hover {
        background: $panel;
        color: $foreground;
    }

    #main.stacked #title,
    #main.stacked #artist,
    #main.stacked #album,
    #main.stacked #progress,
    #main.stacked #transport {
        text-align: center;
    }
    """

    BINDINGS = [
        Binding("space", "toggle_pause", "Play/Pause"),
        Binding("left", "seek_back", "-5s"),
        Binding("right", "seek_forward", "+5s"),
        Binding("shift+left", "seek_back_long", "-30s"),
        Binding("shift+right", "seek_forward_long", "+30s"),
        Binding("n", "next_track", "Next"),
        Binding("p", "prev_track", "Prev"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, tracks: list[Track], player: MpvPlayer | None = None) -> None:
        super().__init__()
        self.register_theme(BRATTY)
        self.tracks = list(tracks)
        self.index = 0
        self.player = player or MpvPlayer()
        self._eof_handled = False
        self._closed = False
        self._stacked: bool | None = None

    def compose(self) -> ComposeResult:
        with Horizontal(id="main"):
            yield CoverArt()
            with Vertical(id="info"):
                yield TitleArt()
                yield ArtistLine()
                yield Static(id="album")
                yield ProgressLine()
                yield TransportBar()

    async def on_mount(self) -> None:
        self.theme = "bratty"
        self._apply_layout()

        try:
            await self.player.start()
        except MpvError as error:
            self.query_one(TitleArt).set_text(str(error))
            return

        if not self.tracks:
            self.query_one(TitleArt).set_text("No audio files found")
            self.query_one(ArtistLine).set_text(
                "Pass a file or folder: player ~/Музыка"
            )
            return

        await self._load(0)
        self.set_interval(0.25, self._tick)

    def _apply_layout(self) -> None:
        stacked = (
            self.size.width >= STACKED_MIN_WIDTH
            and self.size.height >= STACKED_MIN_HEIGHT
        )
        if stacked == self._stacked:
            return
        self._stacked = stacked

        try:
            self.query_one("#main").set_class(stacked, "stacked")
            self.query_one(CoverArt).refresh()
            self.query_one(TitleArt).refresh()
        except Exception:
            pass

    def on_resize(self, event: events.Resize) -> None:
        self._apply_layout()

    async def _load(self, index: int) -> None:
        self.index = index
        track = self.tracks[index]
        self._eof_handled = False

        self.query_one(TitleArt).set_text(track.display_title)
        self.query_one(ArtistLine).set_text(track.display_artist)
        self.query_one("#album", Static).update(track.album)

        cover = artwork.extract_cover(track.path)
        self.query_one(CoverArt).set_cover(cover)
        self.query_one(ProgressLine).set(0, track.duration)

        try:
            await self.player.load(track.path)
            await self.player.set_pause(False)
        except (MpvError, asyncio.TimeoutError):
            pass

    async def _tick(self) -> None:
        if not self.tracks:
            return
        try:
            position = await self.player.try_get_property("time-pos", 0.0)
            duration = await self.player.try_get_property(
                "duration", self.tracks[self.index].duration
            )
            eof = await self.player.try_get_property("eof-reached", False)
        except Exception:
            return

        self.query_one(ProgressLine).set(position, duration)

        if eof and not self._eof_handled:
            self._eof_handled = True
            await self._advance(1)

    async def _advance(self, step: int) -> None:
        if not self.tracks:
            return
        await self._load((self.index + step) % len(self.tracks))

    async def seek_to_fraction(self, fraction: float) -> None:
        if not self.tracks:
            return
        duration = self.query_one(ProgressLine).duration or self.tracks[
            self.index
        ].duration
        if duration <= 0:
            return
        try:
            await self.player.seek_absolute(fraction * duration)
        except (MpvError, asyncio.TimeoutError):
            pass

    async def action_toggle_pause(self) -> None:
        if not self.tracks:
            return
        try:
            await self.player.toggle_pause()
        except (MpvError, asyncio.TimeoutError):
            pass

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
        await self._advance(1)

    async def action_prev_track(self) -> None:
        await self._advance(-1)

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
        await self._stop_player()
