"""Textual-приложение: вертикальная раскладка, крупные имена и прогресс."""

from __future__ import annotations

import asyncio
import textwrap
from bisect import bisect_right

from rich.align import Align
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Horizontal, Vertical
from textual.widgets import Static

from . import artwork, lyrics, names
from .library import Track
from .lyrics import LyricLine
from .mpv import MpvError, MpvPlayer
from .themes import BRATTY, LIME

try:  # настоящие пиксели через TGP/Sixel в поддерживаемых терминалах
    from textual_image.widget import Image as _CoverImage

    HAS_TEXTUAL_IMAGE = True
except Exception:  # pragma: no cover - зависит от окружения
    _CoverImage = None
    HAS_TEXTUAL_IMAGE = False

BAR_FULL = "━"
BAR_EMPTY = "─"
BAR_KNOB = "●"
BAR_DIM = "#3a3a3a"

# Обложка занимает заметную часть высоты, но оставляет место тексту.
COVER_MAX_HEIGHT = 26
# Отступы, альбом, прогресс и кнопки — всё, кроме обложки и имён.
CHROME_ROWS = 10

LYRICS_SEARCHING = "Searching lyrics…"
LYRICS_NONE = "No synced lyrics"
LYRICS_DEBOUNCE = 0.3
LYRICS_HINT = "L — search again"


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
        return names.names_text(self.track, self.artist, self.size.width)


class LyricsView(Static):
    """Экран синхронизированной лирики: текущая строка по центру."""

    def __init__(self) -> None:
        super().__init__(id="lyrics")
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

    def _rows(self, width: int) -> list[tuple[int, str]]:
        rows: list[tuple[int, str]] = []
        for index, line in enumerate(self._lines):
            if not line.text:
                rows.append((index, ""))
                continue
            parts = textwrap.wrap(
                line.text,
                width=max(1, width),
                break_long_words=True,
                break_on_hyphens=False,
            )
            rows.extend((index, part) for part in (parts or [""]))
        return rows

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
            return Align.center(Text(message, style="dim"), vertical="middle")

        rows = self._rows(width)
        if not rows:
            return Text("")

        if self._current >= 0:
            anchor = next(
                (
                    index
                    for index, (line_index, _) in enumerate(rows)
                    if line_index == self._current
                ),
                0,
            )
        else:
            anchor = 0

        if len(rows) <= height:
            top = (height - len(rows)) // 2
            visible: list[tuple[int, str] | None] = (
                [None] * top + rows + [None] * (height - top - len(rows))
            )
        else:
            start = max(0, min(anchor - height // 2, len(rows) - height))
            visible = rows[start : start + height]

        text = Text()
        for position, row in enumerate(visible):
            if position:
                text.append("\n")
            if row is None:
                continue
            line_index, content = row
            if not content:
                continue
            if line_index == self._current:
                text.append(content, style=f"bold {LIME}")
            else:
                text.append(content, style=f"dim {names.ARTIST_COLOR}")
        return text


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
    """Минимальный аудиоплеер: обложка сверху, имена, прогресс, кнопки."""

    CSS = """
    Screen {
        background: $background;
    }

    #main {
        layout: vertical;
        height: 1fr;
        padding: 1 2;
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
        color: $text-muted;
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
        color: $accent;
        text-style: bold;
    }

    GlyphButton:hover {
        background: $panel;
        color: $foreground;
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
        Binding("l", "toggle_lyrics", "Lyrics"),
        Binding("L", "refresh_lyrics", "Reload lyrics"),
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
        self._lyrics_mode = False
        self._lyrics_generation = 0
        self._lyrics_task: asyncio.Task | None = None
        self._lyrics_lines: list[LyricLine] = []
        self._lyrics_misses: set[str] = set()

    def compose(self) -> ComposeResult:
        with Vertical(id="main"):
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

    async def on_mount(self) -> None:
        self.theme = "bratty"
        self.query_one(LyricsView).display = False
        self._apply_layout()

        try:
            await self.player.start()
        except MpvError as error:
            self._show_message(str(error))
            return

        if not self.tracks:
            self._show_message(
                "No audio files found",
                "Pass a file or folder: player ~/Музыка",
            )
            return

        await self._load(0)
        self.set_interval(0.25, self._tick)

    def _show_message(self, title: str, subtitle: str = "") -> None:
        self.query_one(NamesArt).set_track(title, "")
        self.query_one("#album", Static).update(subtitle)
        self._set_cover(None)
        self._lyrics_lines = []
        self._lyrics_generation += 1
        try:
            self.query_one(LyricsView).set_lines([], "")
        except Exception:
            pass
        self._apply_layout()

    def _apply_layout(self) -> None:
        width, height = self.size.width, self.size.height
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

    def on_resize(self, event: events.Resize) -> None:
        self._apply_layout()

    def _set_cover(self, path) -> None:
        try:
            if HAS_TEXTUAL_IMAGE:
                cover = self.query_one("#cover", _CoverImage)
                if path is None:
                    cover.display = False
                else:
                    cover.image = path
                    cover.display = True
            else:
                self.query_one(ViuCover).set_cover(path)
        except Exception:
            pass

    async def _load(self, index: int) -> None:
        self.index = index
        track = self.tracks[index]
        self._eof_handled = False

        self.query_one(NamesArt).set_track(track.display_title, track.display_artist)
        self.query_one("#album", Static).update(track.album.upper())
        self._set_cover(artwork.extract_cover(track.path))
        self.query_one(ProgressLine).set(0, track.duration)
        self.query_one(LyricsView).set_position(0)
        self._begin_lyrics_lookup(track)
        self._apply_layout()

        try:
            await self.player.load(track.path)
            await self.player.set_pause(False)
        except (MpvError, asyncio.TimeoutError):
            pass

    def _begin_lyrics_lookup(self, track: Track, *, refresh: bool = False) -> None:
        """Сбрасывает экран и запускает поиск в фоне, не задерживая mpv."""
        self._lyrics_generation += 1
        generation = self._lyrics_generation
        self._lyrics_lines = []
        view = self.query_one(LyricsView)

        if not lyrics.enabled():
            view.set_lines([], "")
            return

        key = lyrics.cache_key(track)
        if refresh:
            self._lyrics_misses.discard(key)
        elif key in self._lyrics_misses:
            view.set_lines([], LYRICS_NONE)
            return

        view.set_lines([], LYRICS_SEARCHING)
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
            view = self.query_one(LyricsView)
            if lines:
                self._lyrics_misses.discard(key)
                self._lyrics_lines = list(lines)
                view.set_lines(lines)
            else:
                self._lyrics_misses.add(key)
                view.set_lines([], LYRICS_NONE)
            self._apply_layout()
        except asyncio.CancelledError:
            raise
        except Exception:
            if generation == self._lyrics_generation:
                try:
                    self.query_one(LyricsView).set_lines([], LYRICS_NONE)
                except Exception:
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
        self.query_one(LyricsView).set_position(position)

        if eof and not self._eof_handled:
            self._eof_handled = True
            await self._advance(1)

    async def _advance(self, step: int) -> None:
        if not self.tracks:
            return
        await self._load((self.index + step) % len(self.tracks))

    def _set_lyrics_mode(self, enabled: bool) -> None:
        self._lyrics_mode = enabled
        try:
            self.query_one(LyricsView).display = enabled
            self.query_one("#cover-row").display = not enabled
            self.query_one("#album").display = not enabled
        except Exception:
            pass
        self._apply_layout()

    def action_toggle_lyrics(self) -> None:
        if not self.tracks or not lyrics.enabled():
            return
        self._set_lyrics_mode(not self._lyrics_mode)

    def action_refresh_lyrics(self) -> None:
        if not self.tracks or not lyrics.enabled():
            return
        self._set_lyrics_mode(True)
        self._begin_lyrics_lookup(self.tracks[self.index], refresh=True)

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
        if self._lyrics_task is not None and not self._lyrics_task.done():
            self._lyrics_task.cancel()
        await self._stop_player()
