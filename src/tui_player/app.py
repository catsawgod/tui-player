"""Textual-приложение: раскладка, горячие клавиши и обновление прогресса."""

from __future__ import annotations

import asyncio

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Static
from rich.align import Align
from rich.text import Text

from . import artwork
from .library import Track
from .mpv import MpvError, MpvPlayer

BAR_FULL = "━"
BAR_EMPTY = "─"
BAR_KNOB = "●"


def format_time(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        seconds = 0
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class CoverArt(Static):
    """Рисует обложку ANSI-блоками под текущий размер виджета."""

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


class ProgressLine(Static):
    """Полоса прогресса с временем по краям."""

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

        left = format_time(self.position)
        right = format_time(self.duration)
        bar_width = max(1, width - len(left) - len(right) - 2)
        ratio = 0.0 if self.duration <= 0 else min(1.0, self.position / self.duration)
        filled = int(ratio * bar_width)
        filled = min(filled, bar_width)

        text = Text()
        text.append(left + " ", style="bold")
        text.append(BAR_FULL * filled, style="cyan")
        text.append(BAR_KNOB, style="bold cyan")
        remainder = max(0, bar_width - filled - 1)
        text.append(BAR_EMPTY * remainder, style="grey37")
        text.append(" " + right, style="bold")
        return text


class PlayerApp(App):
    """Минимальный аудиоплеер: обложка, теги, play/pause и перемотка."""

    CSS = """
    Screen {
        background: $surface;
    }

    #main {
        height: 1fr;
        padding: 1 2;
    }

    #cover {
        width: 2fr;
        height: 1fr;
        content-align: center middle;
    }

    #info {
        width: 3fr;
        padding: 2 3;
    }

    #title {
        text-style: bold;
        color: $text;
    }

    #artist {
        color: $accent;
        margin-top: 1;
    }

    #album {
        color: $text-muted;
        margin-top: 1;
        margin-bottom: 2;
    }

    #progress {
        height: 1;
        margin-top: 1;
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
        self.tracks = list(tracks)
        self.index = 0
        self.player = player or MpvPlayer()
        self._eof_handled = False
        self._closed = False

    def compose(self) -> ComposeResult:
        with Horizontal(id="main"):
            yield CoverArt()
            with Vertical(id="info"):
                yield Static(id="title")
                yield Static(id="artist")
                yield Static(id="album")
                yield ProgressLine()
        yield Footer()

    async def on_mount(self) -> None:
        try:
            await self.player.start()
        except MpvError as error:
            self.query_one("#title", Static).update(str(error))
            return

        if not self.tracks:
            self.query_one("#title", Static).update("No audio files found")
            self.query_one("#artist", Static).update(
                "Pass a file or folder: player ~/Музыка"
            )
            return

        await self._load(0)
        self.set_interval(0.25, self._tick)

    async def _load(self, index: int) -> None:
        self.index = index
        track = self.tracks[index]
        self._eof_handled = False

        self.query_one("#title", Static).update(track.display_title)
        self.query_one("#artist", Static).update(track.display_artist)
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
