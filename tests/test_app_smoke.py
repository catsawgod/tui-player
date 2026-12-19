from __future__ import annotations

from pathlib import Path

import pytest
from rich.text import Text

from textual.widgets import Footer, Input, Static, Switch
from textual.widgets._footer import FooterKey

from tui_player import config as app_config
from tui_player.app import (
    GEAR_ICON,
    ColorInput,
    LYRICS_SEARCHING,
    PAUSE_ICON,
    PLAY_ICON,
    LyricsView,
    MetadataView,
    NamesArt,
    PlayerApp,
    ProgressLine,
    SettingsScreen,
    WideProgress,
    format_time,
    is_wide_layout,
    metadata_entries,
)
from tui_player.cava import CavaView, render_bars
from tui_player.frame import FramePart
from tui_player.library import Track
from tui_player.lyrics import LyricLine
from tui_player.mpv import MpvError
from tui_player.themes import (
    DEFAULT_PALETTE,
    LIME,
    build_palette,
    contrast_ratio,
    mix_color,
)


@pytest.fixture(autouse=True)
def offline_lyrics(monkeypatch):
    """Тесты не должны ходить в LRCLIB и поднимать cava."""
    monkeypatch.setenv("TUI_PLAYER_NO_LYRICS", "1")
    monkeypatch.setenv("TUI_PLAYER_NO_CAVA", "1")
    monkeypatch.setattr("tui_player.app.LYRICS_DEBOUNCE", 0)


class FakePlayer:
    """Заглушка mpv: запоминает команды, но не трогает звук."""

    def __init__(self) -> None:
        self.loaded: list[str] = []
        self.paused = False
        self.seeks: list[float] = []
        self.absolute_seeks: list[float] = []
        self.position = 3.0
        self.duration = 10.0
        self.eof = False
        self.closed = False

    async def start(self) -> None:
        pass

    async def close(self) -> None:
        self.closed = True

    async def load(self, path) -> None:
        self.loaded.append(str(path))
        self.position = 0.0
        self.eof = False

    async def set_pause(self, value: bool) -> None:
        self.paused = value

    async def toggle_pause(self) -> bool:
        self.paused = not self.paused
        return self.paused

    async def seek(self, seconds: float) -> None:
        self.seeks.append(seconds)
        self.position = max(0.0, self.position + seconds)

    async def seek_absolute(self, seconds: float) -> None:
        self.absolute_seeks.append(seconds)
        self.position = seconds

    async def try_get_property(self, name, default=None):
        if name == "time-pos":
            return self.position
        if name == "duration":
            return self.duration
        if name == "eof-reached":
            return self.eof
        if name == "pause":
            return self.paused
        return default


def make_tracks(tmp_path: Path) -> list[Track]:
    first = tmp_path / "first.mp3"
    second = tmp_path / "second.mp3"
    first.write_bytes(b"")
    second.write_bytes(b"")
    return [
        Track(path=first, title="First", artist="Artist A", duration=10.0),
        Track(path=second, title="Second", artist="Artist B", duration=20.0),
    ]


def test_format_time():
    assert format_time(0) == "00:00"
    assert format_time(65) == "01:05"
    assert format_time(3661) == "1:01:01"
    assert format_time(None) == "00:00"
    assert format_time(-5) == "00:00"


async def test_app_loads_first_track(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)

    async with app.run_test() as pilot:
        await pilot.pause()
        assert player.loaded and player.loaded[0].endswith("first.mp3")
        names = app.query_one(NamesArt)
        assert names.track == "First"
        assert names.artist == "Artist A"


async def test_mpv_start_error_shows_detail(tmp_path: Path):
    class FailingPlayer(FakePlayer):
        async def start(self) -> None:
            raise MpvError("mpv не запустился", "код выхода 3: boom")

    app = PlayerApp(make_tracks(tmp_path), player=FailingPlayer())

    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.query_one(NamesArt).track == "mpv не запустился"
        assert app.query_one(MetadataView).album == "код выхода 3: boom"


async def test_theme_is_bratty(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.theme == "bratty"


async def test_vertical_layout_order(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        main = app.query_one("#standard-view")
        assert [child.id for child in main.children] == [
            "standard-top",
            "cover-row",
            "names",
            "album",
            "lyrics",
            "progress-row",
            "transport",
        ]


async def test_cover_and_progress_centered(tmp_path: Path, monkeypatch):
    from PIL import Image as PILImage

    cover = tmp_path / "cover.png"
    PILImage.new("RGB", (300, 300), (20, 40, 60)).save(cover)
    monkeypatch.setattr(
        "tui_player.app.artwork.extract_cover", lambda path: cover
    )

    for size in ((90, 40), (80, 24)):
        app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            main = app.query_one("#main")
            content_center = main.region.x + main.region.width / 2
            for selector in ("#cover", "#progress"):
                region = app.query_one(selector).region
                widget_center = region.x + region.width / 2
                assert abs(widget_center - content_center) <= 1, (
                    selector,
                    size,
                    widget_center,
                    content_center,
                )


async def test_square_cover_sizing(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        cover = app.query_one("#cover")
        width = int(cover.styles.width.value)
        height = int(cover.styles.height.value)
        assert 4 <= height <= 26
        assert width == height * 2  # квадрат по пикселям (клетка ~1:2)


async def test_small_window_fits(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        for selector in ("#album", "#progress", "#transport"):
            region = app.query_one(selector).region
            assert region.bottom <= 24, selector


async def test_next_and_prev(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)

    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert player.loaded[-1].endswith("second.mp3")

        await pilot.press("p")
        await pilot.pause()
        assert player.loaded[-1].endswith("first.mp3")


async def test_seek_and_pause(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)

    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("space")
        await pilot.pause()
        assert player.paused is True

        await pilot.press("right")
        await pilot.pause()
        assert 5 in player.seeks


async def test_click_progress_seeks(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)

    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        progress = app.query_one(ProgressLine)
        width = progress.size.width
        await pilot.click(progress, offset=(width // 2, 0))
        await pilot.pause()

        assert player.absolute_seeks, "клик по прогрессу не вызвал seek_absolute"
        fraction = player.absolute_seeks[-1] / 10.0
        assert 0.35 <= fraction <= 0.65


async def test_transport_glyphs_clickable(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)

    async with app.run_test() as pilot:
        await pilot.pause()

        await pilot.click("#btn-next")
        await pilot.pause()
        assert player.loaded[-1].endswith("second.mp3")

        await pilot.click("#btn-play")
        await pilot.pause()
        assert player.paused is True

        await pilot.click("#btn-prev")
        await pilot.pause()
        assert player.loaded[-1].endswith("first.mp3")


async def test_empty_library(tmp_path: Path):
    app = PlayerApp([], player=FakePlayer())
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.query_one(NamesArt).track == "No audio files found"


async def _wait_for_lyrics(pilot, view: LyricsView, count: int = 1) -> None:
    for _ in range(50):
        if len(view._lines) >= count:
            return
        if view._status and view._status != LYRICS_SEARCHING:
            return
        await pilot.pause(0.02)


async def test_lyrics_screen_toggle_and_highlight(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    sample = [
        LyricLine(0.0, "ONE"),
        LyricLine(5.0, "TWO"),
        LyricLine(10.0, "THREE"),
    ]
    monkeypatch.setattr(
        "tui_player.app.lyrics.load_lyrics",
        lambda track, refresh=False: sample,
    )

    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause(0.05)
        view = app.query_one("#lyrics", LyricsView)
        await _wait_for_lyrics(pilot, view, count=3)
        assert [line.text for line in view._lines] == ["ONE", "TWO", "THREE"]

        await pilot.press("1")
        await pilot.pause()
        assert view.display is True
        assert app.query_one("#cover-row").display is False
        assert app.query_one("#album").display is False

        view.set_position(6.0)
        rendered = view.render()
        assert isinstance(rendered, Text)
        assert "TWO" in rendered.plain
        styles = " ".join(str(span.style) for span in rendered.spans)
        assert LIME in styles

        await pilot.press("1")
        await pilot.pause()
        assert view.display is False
        assert app.query_one("#cover-row").display is True
        assert app.query_one("#album").display is True


async def test_lyrics_screen_fits_small_window(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    monkeypatch.setattr(
        "tui_player.app.lyrics.load_lyrics",
        lambda track, refresh=False: [LyricLine(0.0, "ONE")],
    )

    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.05)
        await _wait_for_lyrics(pilot, app.query_one(LyricsView))
        await pilot.press("1")
        await pilot.pause()
        for selector in ("#lyrics", "#progress", "#transport"):
            assert app.query_one(selector).region.bottom <= 24, selector


async def test_refresh_lyrics_refetches(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    calls: list[bool] = []

    def fake(track, refresh=False):
        calls.append(refresh)
        text = "NEW" if refresh else "OLD"
        return [LyricLine(0.0, text)]

    monkeypatch.setattr("tui_player.app.lyrics.load_lyrics", fake)

    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test() as pilot:
        await pilot.pause(0.05)
        view = app.query_one(LyricsView)
        await _wait_for_lyrics(pilot, view)
        assert calls == [False]
        assert view._lines[0].text == "OLD"

        await pilot.press("L")
        for _ in range(50):
            if len(calls) >= 2 and view._lines and view._lines[0].text == "NEW":
                break
            await pilot.pause(0.02)

        assert calls[-1] is True
        assert view._lines[0].text == "NEW"


async def test_stale_lyrics_result_is_ignored(tmp_path: Path, monkeypatch):
    import time

    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)

    def fake(track, refresh=False):
        if track.title == "First":
            time.sleep(0.2)
        return [LyricLine(0.0, track.title.upper())]

    monkeypatch.setattr("tui_player.app.lyrics.load_lyrics", fake)

    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test() as pilot:
        await pilot.pause(0.02)
        await pilot.press("n")

        view = app.query_one(LyricsView)
        for _ in range(50):
            if view._lines and view._lines[0].text == "SECOND":
                break
            await pilot.pause(0.02)
        assert view._lines[0].text == "SECOND"

        # Ждём, пока «медленный» ответ по первому треку точно завершится.
        await pilot.pause(0.3)
        assert view._lines[0].text == "SECOND"


async def test_missing_lyrics_shows_status(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    monkeypatch.setattr(
        "tui_player.app.lyrics.load_lyrics",
        lambda track, refresh=False: [],
    )

    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test() as pilot:
        await pilot.pause(0.05)
        view = app.query_one(LyricsView)
        await _wait_for_lyrics(pilot, view)
        assert view._status == "No synced lyrics"

        await pilot.press("1")
        await pilot.pause()
        assert view.display is True
        assert view._status == "No synced lyrics"


def test_is_wide_layout_thresholds():
    assert is_wide_layout(140, 40)
    assert is_wide_layout(120, 30)
    assert is_wide_layout(100, 20)
    assert not is_wide_layout(99, 40)
    assert not is_wide_layout(90, 30)
    assert not is_wide_layout(100, 80)  # почти квадрат
    assert not is_wide_layout(100, 19)


async def test_wide_layout_structure(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        assert app._wide_mode is True
        assert app.query_one("#standard-view").display is False
        assert app.query_one("#wide-view").display is True

        top = app.query_one("#wide-top")
        assert [child.id for child in top.children] == [
            "wide-btn-prev",
            "wide-btn-play",
            "wide-btn-next",
            "wide-elapsed",
            "wide-progress",
            "wide-total",
            "wide-btn-settings",
        ]

        body = app.query_one("#wide-body")
        assert [child.id for child in body.children] == ["wide-left", "wide-right"]
        assert [child.id for child in app.query_one("#wide-left").children] == [
            "wide-cover",
            "wide-meta",
        ]
        assert [child.id for child in app.query_one("#wide-right").children] == [
            "wide-lyrics",
            "wide-cava",
        ]

        assert top.region.bottom <= body.region.y
        left = app.query_one("#wide-left").region
        right = app.query_one("#wide-right").region
        assert right.x - left.right >= 4
        assert right.right <= 140
        assert body.region.bottom <= 40


async def test_resize_switches_layouts_and_back(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        assert app.query_one("#standard-view").display is True
        assert app.query_one("#wide-view").display is False

        await pilot.resize_terminal(140, 40)
        await pilot.pause()
        assert app.query_one("#standard-view").display is False
        assert app.query_one("#wide-view").display is True

        await pilot.resize_terminal(90, 40)
        await pilot.pause()
        assert app.query_one("#standard-view").display is True
        assert app.query_one("#wide-view").display is False
        assert app.query_one("#cover-row").display is True
        assert app.query_one("#album").display is True


async def test_wide_cover_is_wider_than_standard(tmp_path: Path, monkeypatch):
    from PIL import Image as PILImage

    cover = tmp_path / "cover.png"
    PILImage.new("RGB", (300, 300), (20, 40, 60)).save(cover)
    monkeypatch.setattr(
        "tui_player.app.artwork.extract_cover", lambda path: cover
    )

    widths = []
    for size in ((90, 40), (140, 40)):
        app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            widget = app.query_one(
                "#wide-cover" if size[0] >= 100 else "#cover"
            )
            width = int(widget.styles.width.value)
            height = int(widget.styles.height.value)
            assert width == height * 2
            widths.append(width)

    assert widths[1] > widths[0]


async def test_wide_metadata_wraps_without_overflow(tmp_path: Path):
    long_title = (
        "A very long song title that should wrap over several lines "
        "in the left column"
    )
    long_artist = "An artist with a similarly long name"
    long_album = "An album with a long enough name to wrap too"
    track = Track(
        path=tmp_path / "long.mp3",
        title=long_title,
        artist=long_artist,
        album=long_album,
        duration=10.0,
    )
    track.path.write_bytes(b"")

    app = PlayerApp([track], player=FakePlayer())
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        meta = app.query_one(MetadataView)
        rendered = meta.render().plain
        lines = rendered.splitlines()
        assert len(lines) > 3
        assert lines[0].startswith("Song: ")
        assert lines[1] and not lines[1].startswith(" ")  # продолжение под словом
        assert any(line.startswith("Artist: ") for line in lines)
        assert any(line.startswith("Album: ") for line in lines)

        # Продолжения начинаются с первого столбца, под словом «Album:».
        entries = metadata_entries("T", "A", long_album, 20)
        album_index = next(
            i for i, (prefix, _) in enumerate(entries) if prefix == "Album: "
        )
        assert album_index + 1 < len(entries)
        assert entries[album_index][0] == "Album: "
        for prefix, value in entries[album_index + 1 :]:
            assert prefix == ""
            assert value and not value.startswith(" ")
        assert meta.region.bottom <= app.query_one("#wide-body").region.bottom
        assert meta.region.right <= app.query_one("#wide-right").region.x


async def test_wide_top_row_progress_and_click(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        player.position = 3.0
        await pilot.pause(0.3)
        assert app.query_one("#wide-elapsed").render().plain == "00:03"
        assert app.query_one("#wide-total").render().plain == "00:10"

        progress = app.query_one(WideProgress)
        rendered = progress.render()
        styles = " ".join(str(span.style) for span in rendered.spans)
        assert LIME in styles
        assert "#ffffff" in styles

        await pilot.click(progress, offset=(int(progress.size.width * 0.75), 0))
        await pilot.pause()
        assert player.absolute_seeks
        fraction = player.absolute_seeks[-1] / 10.0
        assert 0.65 <= fraction <= 0.85


async def test_wide_transport_glyphs(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        await pilot.click("#wide-btn-next")
        await pilot.pause()
        assert player.loaded[-1].endswith("second.mp3")

        await pilot.click("#wide-btn-play")
        await pilot.pause()
        assert player.paused is True

        await pilot.click("#wide-btn-prev")
        await pilot.pause()
        assert player.loaded[-1].endswith("first.mp3")


async def test_wide_lyrics_right_aligned_and_lime(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    sample = [
        LyricLine(0.0, "ONE"),
        LyricLine(5.0, "TWO"),
        LyricLine(10.0, "THREE"),
    ]
    monkeypatch.setattr(
        "tui_player.app.lyrics.load_lyrics",
        lambda track, refresh=False: sample,
    )

    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        player.position = 6.0
        await pilot.pause(0.3)
        view = app.query_one("#wide-lyrics", LyricsView)
        cava = app.query_one(CavaView)
        assert view.display is True
        assert cava.display is False

        rendered = view.render()
        assert isinstance(rendered, Text)
        width = view.size.width
        lines = rendered.plain.splitlines()
        nonempty = [line for line in lines if line.strip()]
        assert [line.strip() for line in nonempty] == ["ONE", "TWO", "THREE"]
        assert all(len(line) == width for line in nonempty)

        two = next(line for line in nonempty if "TWO" in line)
        assert two.endswith("TWO")
        assert two.startswith(" ")

        base = rendered.plain.index("TWO")
        styles = {
            (span.start, span.end): str(span.style) for span in rendered.spans
        }
        assert LIME in styles[(base, base + 3)]
        one_base = rendered.plain.index("ONE")
        assert LIME not in styles.get((one_base, one_base + 3), "")


async def test_wide_l_toggles_between_lyrics_and_cava(
    tmp_path: Path, monkeypatch
):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    monkeypatch.setattr(
        "tui_player.app.lyrics.load_lyrics",
        lambda track, refresh=False: [LyricLine(0.0, "ONE")],
    )

    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause(0.3)
        view = app.query_one("#wide-lyrics", LyricsView)
        cava = app.query_one(CavaView)
        assert view.display is True and cava.display is False

        await pilot.press("1")
        await pilot.pause()
        assert view.display is False and cava.display is True

        await pilot.press("1")
        await pilot.pause()
        assert view.display is True and cava.display is False


async def test_wide_uses_cava_when_no_lyrics(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    monkeypatch.setattr(
        "tui_player.app.lyrics.load_lyrics",
        lambda track, refresh=False: [],
    )

    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause(0.3)
        view = app.query_one("#wide-lyrics", LyricsView)
        cava = app.query_one(CavaView)
        assert view.display is False
        assert cava.display is True
        assert cava._active is True

        # Без лирики `1` не уводит панель с визуализатора.
        await pilot.press("1")
        await pilot.pause()
        assert view.display is False and cava.display is True


async def test_standard_layout_unchanged_on_narrow(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert app._wide_mode is False
        assert app.query_one("#standard-view").display is True
        assert app.query_one("#wide-view").display is False
        assert app.query_one("#cover-row").display is True
        for selector in ("#album", "#progress", "#transport"):
            assert app.query_one(selector).region.bottom <= 24


def _style_at(text: Text, needle: str) -> str:
    index = text.plain.index(needle)
    for span in text.spans:
        if span.start <= index < span.end:
            return str(span.style)
    return ""


def _brightness(color: str) -> int:
    color = color.lstrip("#")
    return int(color[0:2], 16) + int(color[2:4], 16) + int(color[4:6], 16)


async def test_wide_metadata_labels_white_values_grey(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        rendered = app.query_one(MetadataView).render()
        # Подписи белые.
        for label in ("Song:", "Artist:", "Album:"):
            assert "#ffffff" in _style_at(rendered, label)
        # Значения серые.
        for value in ("First", "Artist A"):
            assert "#ffffff" not in _style_at(rendered, value)
            assert "#8f8f8f" in _style_at(rendered, value)


async def test_lyrics_only_one_previous_line_and_fade(
    tmp_path: Path, monkeypatch
):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    sample = [
        LyricLine(0.0, "LINE ZERO"),
        LyricLine(1.0, "LINE ONE"),
        LyricLine(2.0, "LINE TWO"),
        LyricLine(3.0, "LINE THREE"),
        LyricLine(4.0, "LINE FOUR"),
    ]
    monkeypatch.setattr(
        "tui_player.app.lyrics.load_lyrics",
        lambda track, refresh=False: sample,
    )

    player = FakePlayer()
    player.position = 2.5
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause(0.3)
        view = app.query_one("#wide-lyrics", LyricsView)
        view.set_position(2.5)
        rendered = view.render()
        assert isinstance(rendered, Text)
        lines = rendered.plain.splitlines()

        # Строка 1 — только одна предыдущая, строка 2 — текущая.
        assert lines[0].strip() == "LINE ONE"
        assert lines[1].strip() == "LINE TWO"
        assert lines[2].strip() == "LINE THREE"
        assert lines[3].strip() == "LINE FOUR"
        assert "LINE ZERO" not in rendered.plain

        assert LIME in _style_at(rendered, "LINE TWO")
        assert LIME not in _style_at(rendered, "LINE ONE")

        # Нижние строки темнеют к низу панели.
        def hex_color(needle: str) -> str:
            style = _style_at(rendered, needle)
            return next(
                (part for part in style.split() if part.startswith("#")), ""
            )

        first_fade = hex_color("LINE THREE")
        last_fade = hex_color("LINE FOUR")
        assert first_fade and last_fade
        assert _brightness(last_fade) < _brightness(first_fade)
        assert _brightness(last_fade) < _brightness("#8f8f8f")


async def test_play_pause_button_shows_action(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        assert app.query_one("#btn-play").render().plain == PAUSE_ICON
        assert app.query_one("#wide-btn-play").render().plain == PAUSE_ICON

        await pilot.press("space")
        await pilot.pause()
        assert player.paused is True
        assert app.query_one("#btn-play").render().plain == PLAY_ICON
        assert app.query_one("#wide-btn-play").render().plain == PLAY_ICON

        await pilot.press("space")
        await pilot.pause()
        assert player.paused is False
        assert app.query_one("#btn-play").render().plain == PAUSE_ICON


async def test_end_of_track_stops_without_auto_switch(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        assert len(player.loaded) == 1

        player.position = 9.9
        player.eof = True
        await pilot.pause(0.35)

        # Автоперехода нет, трек остался первым.
        assert app.index == 0
        assert len(player.loaded) == 1
        assert app.query_one("#btn-play").render().plain == PLAY_ICON
        progress = app.query_one(ProgressLine)
        assert progress.duration == 10.0
        assert progress.position == 10.0

        # play в конце перезапускает текущий трек с начала.
        await pilot.press("space")
        await pilot.pause()
        assert app.index == 0
        assert player.loaded[-1].endswith("first.mp3")
        assert player.eof is False
        assert app.query_one("#btn-play").render().plain == PAUSE_ICON
        assert app.query_one(ProgressLine).position == 0.0


async def test_next_stops_at_last_track(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert app.index == 1
        assert player.loaded[-1].endswith("second.mp3")

        await pilot.press("n")
        await pilot.pause()
        assert app.index == 1
        assert player.loaded[-1].endswith("second.mp3")
        assert len(player.loaded) == 2


async def test_previous_rewinds_then_switches(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        original = list(player.loaded)

        # Не в начале трека: previous только перематывает в 0.
        player.position = 5.0
        await pilot.press("p")
        await pilot.pause()
        assert player.loaded == original
        assert player.absolute_seeks[-1] == 0.0
        assert app.query_one(ProgressLine).position == 0.0

        # В начале первого трека: остаёмся на нём (перемотка в 0).
        player.position = 1.0
        await pilot.press("p")
        await pilot.pause()
        assert player.loaded == original
        assert player.absolute_seeks[-1] == 0.0

        # Перешли на второй, он в начале — previous возвращает на первый.
        player.position = 0.0
        await pilot.press("n")
        await pilot.pause()
        assert player.loaded[-1].endswith("second.mp3")
        player.position = 1.0
        await pilot.press("p")
        await pilot.pause()
        assert player.loaded[-1].endswith("first.mp3")


async def test_previous_at_end_rewinds_current(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert app.index == 1
        loaded_before = len(player.loaded)

        player.position = 20.0
        player.eof = True
        await pilot.pause(0.35)
        assert app._finished is True

        # Первое previous — в начало текущего (второго) трека, не на первый.
        await pilot.press("p")
        await pilot.pause()
        assert app.index == 1
        assert player.loaded[-1].endswith("second.mp3")
        assert len(player.loaded) == loaded_before + 1
        assert app.query_one(ProgressLine).position == 0.0
        assert app.query_one("#btn-play").render().plain == PLAY_ICON
        assert player.eof is False

        # Второе previous (уже в начале) — на предыдущий трек.
        await pilot.press("p")
        await pilot.pause()
        assert app.index == 0
        assert player.loaded[-1].endswith("first.mp3")


async def test_key_1_toggles_standard_lyrics_and_l_is_unbound(
    tmp_path: Path, monkeypatch
):
    monkeypatch.delenv("TUI_PLAYER_NO_LYRICS", raising=False)
    monkeypatch.setattr(
        "tui_player.app.lyrics.load_lyrics",
        lambda track, refresh=False: [LyricLine(0.0, "ONE")],
    )
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.05)
        view = app.query_one("#lyrics", LyricsView)
        await _wait_for_lyrics(pilot, view)

        assert view.display is False
        await pilot.press("1")
        await pilot.pause()
        assert view.display is True

        await pilot.press("1")
        await pilot.pause()
        assert view.display is False

        await pilot.press("l")
        await pilot.pause()
        assert view.display is False


async def test_frame_toggle_with_key_2_and_border_geometry(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        selectors = ("#frame-top", "#frame-bottom", "#frame-left", "#frame-right")
        assert app._frame_enabled is False
        for selector in selectors:
            assert app.query_one(selector).display is False
        cava = app.query_one(CavaView)
        assert cava._active is False

        await pilot.press("2")
        await pilot.pause()

        assert app._frame_enabled is True
        for selector in selectors:
            assert app.query_one(selector).display is True
        # Рамка занимает ровно по одной клетке с каждой стороны окна.
        top = app.query_one("#frame-top")
        bottom = app.query_one("#frame-bottom")
        left = app.query_one("#frame-left")
        right = app.query_one("#frame-right")
        main = app.query_one("#main")
        assert top.region.y == 0 and top.region.height == 1
        assert top.region.width == 90
        assert bottom.region.bottom == 40 and bottom.region.height == 1
        assert left.region.x == 0 and left.region.width == 1
        assert right.region.right == 90 and right.region.width == 1
        assert main.region.x >= 1 and main.region.right <= 89
        assert main.region.y >= 1 and main.region.bottom <= 39
        # В узком окне cava всё равно работает ради рамки.
        assert cava._active is True

        pattern = top.render().plain
        assert len(pattern) == 90
        assert all(char in "✿·✦·❀·★·❁·✧·✺·❋·" for char in pattern)
        assert any(char in pattern for char in "✿❀❁★")

        # Звук ведёт рамку от чистого чёрного к акценту.
        app._on_cava_frame([0.0] * 64)
        dark = top.render()
        app._on_cava_frame([1.0] * 64)
        bright = top.render()
        assert any("#000000" in str(span.style) for span in dark.spans)
        assert any(LIME in str(span.style) for span in bright.spans)

        await pilot.press("2")
        await pilot.pause()
        assert app._frame_enabled is False
        for selector in selectors:
            assert app.query_one(selector).display is False
        assert cava._active is False


async def test_frame_canvas_shrinks_wide_threshold(tmp_path: Path):
    # 100×20 — широкая без рамки; с рамкой внутренняя область 98×18 уже нет.
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(100, 20)) as pilot:
        await pilot.pause()
        assert app._wide_mode is True

        await pilot.press("2")
        await pilot.pause()
        assert app._frame_enabled is True
        assert app._wide_mode is False
        assert app.query_one("#standard-view").display is True
        assert app.query_one("#wide-view").display is False

        await pilot.press("2")
        await pilot.pause()
        assert app._wide_mode is True


# --- Настройки, тема, футер и keys.toml ------------------------------------


async def test_frame_gradient_uses_custom_accent_and_background(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        app.app_config.accent = "#ff00aa"
        app.app_config.background = "#102030"
        app._refresh_theme()
        await pilot.pause()
        for part in app.query(FramePart):
            assert part._accent == "#ff00aa"
            assert part._background == "#102030"
        cava = app.query_one(CavaView)
        assert cava.accent == "#ff00aa"
        assert cava.background == "#102030"
        await pilot.press("2")
        await pilot.pause()
        top = app.query_one("#frame-top")
        app._on_cava_frame([1.0] * 64)
        bright = top.render()
        app._on_cava_frame([0.0] * 64)
        silent = top.render()
        assert any("#ff00aa" in str(span.style) for span in bright.spans)
        assert all("#102030" in str(span.style) for span in silent.spans)
        assert not any("#000000" in str(span.style) for span in silent.spans)
        assert not any("#ffffff" in str(span.style) for span in bright.spans)


async def test_gear_in_both_layouts_opens_settings(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        gear = app.query_one("#btn-settings")
        assert gear.render().plain == GEAR_ICON
        assert app.query_one("#standard-top").region.y <= gear.region.y
        assert gear.region.right <= 90
        assert app.query_one("#wide-btn-settings").render().plain == GEAR_ICON

        await pilot.click("#btn-settings")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, SettingsScreen)

        # В широкой раскладке шестерёнка стоит последней в строке с временем.
        await pilot.resize_terminal(140, 40)
        await pilot.pause()
        top = app.query_one("#wide-top")
        gear_wide = app.query_one("#wide-btn-settings")
        assert top.children[-1] is gear_wide
        assert gear_wide.region.right <= 140
        await pilot.click("#wide-btn-settings")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen)
        await pilot.press("escape")
        await pilot.pause()

        await pilot.press("s")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen)


async def test_default_time_white_and_gear_grey(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        progress = app.query_one(ProgressLine).render()
        left = _style_at(progress, "00:00")
        assert "#ffffff" in left
        assert progress.plain.count("00:") == 2
        assert "#ffffff" in _style_at(progress, "00:10")
        gear = app.query_one("#btn-settings")
        assert gear.render().plain == GEAR_ICON
        gear_color = str(gear.styles.color).lower()
        assert "143" in gear_color  # приглушённо-серый #8f8f8f, не белый/акцент

        await pilot.resize_terminal(140, 40)
        await pilot.pause()
        app._sync_playback_views(5.0, 10.0)
        wide = app.query_one(WideProgress).render()
        wide_styles = " ".join(str(span.style) for span in wide.spans)
        assert "#ffffff" in wide_styles  # пройденная часть белая
        assert "#b4dd1e" in wide_styles  # бегунок лаймовый
        wide_gear = app.query_one("#wide-btn-settings")
        wide_gear_color = str(wide_gear.styles.color).lower()
        assert "143" in wide_gear_color


async def test_settings_apply_custom_accent_everywhere(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        accent = app.screen.query_one("#settings-accent", Input)
        background = app.screen.query_one("#settings-background", Input)
        assert accent.value == "#b4dd1e"
        assert background.value == "#000000"
        accent.value = "#FF00AA"
        background.value = "#000000"
        await pilot.click("#settings-apply")
        await pilot.pause()

        assert app.app_config.accent == "#ff00aa"
        assert app.palette.accent == "#ff00aa"
        assert app.palette.accent_text == "#ff00aa"
        theme = app.current_theme
        assert theme.name == "bratty"
        assert theme.background == "#000000"
        variables = app.get_css_variables()
        assert variables["player-accent"].lower() == "#ff00aa"
        assert variables["player-accent-raw"].lower() == "#ff00aa"

        saved = app_config.config_path().read_text(encoding="utf-8")
        assert 'accent = "#ff00aa"' in saved
        assert 'background = "#000000"' in saved

        # Cava получает новый акцент и рисует им вершину градиента.
        cava = app.query_one(CavaView)
        assert cava.accent == "#ff00aa"
        cava.stream.bars = [1.0] * 64
        rendered = render_bars(cava.stream.bars, 40, 6, accent=cava.accent)
        styles = " ".join(str(span.style) for span in rendered.spans)
        assert "#ff00aa" in styles
        assert LIME not in styles

        # Полоса прогресса и её бегунок тоже используют акцент.
        rendered = app.query_one(WideProgress).render()
        styles = " ".join(str(span.style) for span in rendered.spans)
        assert "#ff00aa" in styles

        # Рамка вокруг окна красится в тот же акцент.
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("2")
        await pilot.pause()
        app._on_cava_frame([1.0] * 64)
        top = app.query_one("#frame-top")
        assert any("#ff00aa" in str(span.style) for span in top.render().spans)

        # Текущая строка лирики тоже акцентная.
        app._set_lyrics_state(
            [LyricLine(0.0, "ONE"), LyricLine(1.0, "TWO")], ""
        )
        await pilot.pause()
        view = app.query_one("#wide-lyrics", LyricsView)
        view.set_position(1.5)
        rendered = view.render()
        assert "#ff00aa" in _style_at(rendered, "TWO")
        assert LIME not in _style_at(rendered, "TWO")


async def test_settings_light_background_adapts_ui(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        app.screen.query_one("#settings-accent", Input).value = "#b4dd1e"
        app.screen.query_one("#settings-background", Input).value = "#ffffff"
        await pilot.click("#settings-apply")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()

        palette = app.palette
        assert palette == build_palette("#b4dd1e", "#ffffff")
        assert palette.dark is False
        assert palette.foreground == "#000000"
        assert app.current_theme.dark is False
        assert app.has_class("-light-mode")
        # Акцент не перекрашивается на светлом фоне: он один для UI, cava и рамки.
        assert palette.accent == "#b4dd1e"
        assert palette.accent_text == "#b4dd1e"
        assert palette.accent_text == palette.accent
        variables = app.get_css_variables()
        assert variables["player-bg"].lower() == "#ffffff"
        assert variables["player-fg"].lower() == "#000000"
        assert variables["player-accent"].lower() == "#b4dd1e"
        assert variables["player-accent-raw"].lower() == "#b4dd1e"

        # Метаданные переходят на тёмные подписи и читаемый серый.
        meta = app.query_one(MetadataView).render()
        assert "#000000" in _style_at(meta, "Song:")
        assert "#ffffff" not in _style_at(meta, "Song:")
        value_style = _style_at(meta, "First")
        assert "#000000" not in value_style
        assert "#ffffff" not in value_style
        assert contrast_ratio(palette.muted, "#ffffff") >= 4.5

        # Широкая полоса: заполнение тёмное, бегунок — контрастный акцент.
        app._sync_playback_views(5.0, 10.0)
        wide = app.query_one(WideProgress).render()
        wide_styles = " ".join(str(span.style) for span in wide.spans)
        assert "#000000" in wide_styles
        assert "#ffffff" not in wide_styles
        assert palette.accent_text in wide_styles

        # Cava по-прежнему использует сам акцент, не затемнённый вариант,
        # а градиент идёт от цвета фона (белого) к акценту.
        cava = app.query_one(CavaView)
        assert cava.accent == "#b4dd1e"
        assert cava.background == "#ffffff"
        cava.stream.bars = [1.0] * 64
        rendered = render_bars(
            cava.stream.bars,
            40,
            6,
            accent=cava.accent,
            background=cava.background,
        )
        styles = " ".join(str(span.style) for span in rendered.spans)
        assert "#b4dd1e" in styles
        # Нижний ряд — смесь белого фона с акцентом, а не чёрный.
        bottom_mix = mix_color("#ffffff", "#b4dd1e", 1 / 6)
        assert bottom_mix in styles
        for part in app.query(FramePart):
            assert part._accent == "#b4dd1e"
            assert part._background == "#ffffff"

        # Лирика ниже текущей затухает к светлому фону, а не к чёрному.
        app._set_lyrics_state(
            [
                LyricLine(0.0, "ONE"),
                LyricLine(1.0, "TWO"),
                LyricLine(2.0, "THREE"),
            ],
            "",
        )
        await pilot.pause()
        view = app.query_one("#wide-lyrics", LyricsView)
        view.set_position(0.5)
        rendered = view.render()
        third_style = _style_at(rendered, "THREE")
        color = next(part for part in third_style.split() if part.startswith("#"))
        brightness = sum(int(color[i : i + 2], 16) for i in (1, 3, 5))
        muted_brightness = sum(
            int(palette.muted[i : i + 2], 16) for i in (1, 3, 5)
        )
        assert muted_brightness < brightness < 3 * 255  # светлее muted, но не белый
        # Текущая строка — тот же акцент, что и везде.
        assert "#b4dd1e" in _style_at(rendered, "ONE")

        # В обычной раскладке имена и время тоже тёмные на белом.
        app._sync_playback_views(0.0, 10.0)
        await pilot.resize_terminal(90, 40)
        await pilot.pause()
        names = app.query_one(NamesArt).render()
        track_style = _style_at(names, "FIRST")
        assert "#000000" in track_style
        assert "#ffffff" not in track_style
        progress = app.query_one(ProgressLine).render()
        assert "#000000" in _style_at(progress, "00:00")
        assert "#ffffff" not in _style_at(progress, "00:00")
        assert "#000000" in _style_at(progress, "00:10")


async def test_color_inputs_keep_non_erasable_hash_prefix(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        accent = app.screen.query_one("#settings-accent", ColorInput)
        background = app.screen.query_one("#settings-background", ColorInput)
        assert accent.value == "#b4dd1e"
        assert background.value == "#000000"

        accent.focus()
        await pilot.pause()
        await pilot.press("home")
        await pilot.press("backspace")
        assert accent.value == "#b4dd1e"
        assert accent.cursor_position == 1

        # Delete справа от решётки стирает цифру, но саму решётку не трогает.
        await pilot.press("delete")
        assert accent.value == "#4dd1e"

        # Выделение всего не захватывает решётку; после удаления остаётся #.
        await pilot.press("ctrl+shift+a")
        await pilot.press("backspace")
        assert accent.value == "#"
        assert accent.cursor_position == 1

        # Ввод продолжает код сразу после решётки.
        for key in "ff00aa":
            await pilot.press(key)
        assert accent.value == "#ff00aa"

        # Значение без решётки при установке тоже получает префикс.
        background.value = "ffffff"
        await pilot.pause()
        assert background.value == "#ffffff"

        await pilot.click("#settings-apply")
        await pilot.pause()
        assert app.app_config.accent == "#ff00aa"
        assert app.app_config.background == "#ffffff"
        assert app.palette.accent_text == "#ff00aa"


async def test_settings_invalid_color_not_applied(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        app.screen.query_one("#settings-accent", Input).value = "red"
        app.screen.query_one("#settings-background", Input).value = "#000000"
        await pilot.click("#settings-apply")
        await pilot.pause()

        assert isinstance(app.screen, SettingsScreen)
        assert app.palette == DEFAULT_PALETTE
        assert app.app_config.accent == "#b4dd1e"
        status = app.screen.query_one("#settings-status", Static)
        assert "invalid" in str(status.render()).lower()
        assert status.has_class("-error")
        assert not app_config.config_path().exists()


async def test_footer_toggle_is_saved_and_restored(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        footer = app.query_one("#footer", Footer)
        assert footer.display is False
        assert app.app_config.footer is False

        await pilot.press("s")
        await pilot.pause()
        switch = app.screen.query_one("#settings-footer", Switch)
        assert switch.value is False
        switch.toggle()
        await pilot.pause()
        assert switch.value is True
        assert footer.display is True
        assert app.app_config.footer is True
        assert footer.region.bottom == 40
        assert app.query_one("#main").region.bottom <= footer.region.y
        saved = app_config.config_path().read_text(encoding="utf-8")
        assert "footer = true" in saved

        # Футер показывает пользовательские биндинги и не ломает раскладку.
        keys_text = '[keys]\nnext_track = "j"\n'
        app_config.keys_path().write_text(keys_text, encoding="utf-8")
        await pilot.click("#settings-apply")
        await pilot.pause()
        labels = [
            key.key_display for key in footer.query(FooterKey)
        ]
        assert "j" in labels
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("j")
        await pilot.pause()
        assert app.index == 1

        switch = app.screen.query_one("#settings-footer", Switch) if isinstance(
            app.screen, SettingsScreen
        ) else None
        # Выключаем футер и проверяем, что он исчез и сохранился выключенным.
        await pilot.press("s")
        await pilot.pause()
        switch = app.screen.query_one("#settings-footer", Switch)
        switch.toggle()
        await pilot.pause()
        assert footer.display is False
        assert "footer = false" in app_config.config_path().read_text(
            encoding="utf-8"
        )

    # Следующий запуск читает config.toml и снова включает футер.
    saved_cfg = app_config.AppConfig(
        accent="#b4dd1e", background="#000000", footer=True
    )
    app_config.save_config(saved_cfg)
    app2 = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app2.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        assert app2.app_config.footer is True
        assert app2.query_one("#footer", Footer).display is True


async def test_apply_reloads_keys_and_footer_from_disk(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp(make_tracks(tmp_path), player=player)
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()

        # Внешний редактор поменял footer в config.toml, пока окно открыто.
        app_config.save_config(
            app_config.AppConfig(accent="#123456", background="#000000", footer=True)
        )
        # А keys.toml переназначил next_track на j.
        app_config.keys_path().write_text(
            '[keys]\nnext_track = "j"\n', encoding="utf-8"
        )

        await pilot.click("#settings-apply")
        await pilot.pause()
        assert app.app_config.footer is True
        assert app.query_one("#footer", Footer).display is True
        assert app.screen.query_one("#settings-footer", Switch).value is True
        # Цвета из полей окна сохранились поверх старого accent в файле.
        assert app.app_config.accent == "#b4dd1e"
        assert 'accent = "#b4dd1e"' in app_config.config_path().read_text(
            encoding="utf-8"
        )

        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("j")
        await pilot.pause()
        assert app.index == 1
        # Старая клавиша n больше не привязана к next_track.
        await pilot.press("n")
        await pilot.pause()
        assert app.index == 1


async def test_invalid_keys_report_but_apply_still_works(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        app_config.keys_path().write_text("[keys\nbroken = ", encoding="utf-8")
        await pilot.click("#settings-apply")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen)
        status = app.screen.query_one("#settings-status", Static)
        assert "keys.toml" in str(status.render())
        # Битый файл не перезаписан, биндинги остались рабочими.
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert app.index == 1


async def test_open_keys_toml_uses_system_xdg_open(tmp_path: Path, monkeypatch):
    called: list[tuple[list[str], dict]] = []

    def fake_popen(args, **kwargs):
        called.append((list(args), kwargs))
        return object()

    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        monkeypatch.setattr(
            "tui_player.app.shutil.which", lambda name: "/usr/bin/xdg-open"
        )
        monkeypatch.setattr("tui_player.app.subprocess.Popen", fake_popen)
        await pilot.press("s")
        await pilot.pause()
        await pilot.click("#settings-open-keys")
        await pilot.pause()

        assert called
        args, kwargs = called[-1]
        assert args == ["/usr/bin/xdg-open", str(app_config.keys_path())]
        assert kwargs.get("start_new_session") is True
        assert app_config.keys_path().exists()
        status = str(app.screen.query_one("#settings-status", Static).render())
        assert "keys.toml" in status


async def test_open_keys_without_xdg_open_reports_error(tmp_path: Path, monkeypatch):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(90, 40)) as pilot:
        await pilot.pause()
        monkeypatch.setattr("tui_player.app.shutil.which", lambda name: None)
        await pilot.press("s")
        await pilot.pause()
        await pilot.click("#settings-open-keys")
        await pilot.pause()
        status = app.screen.query_one("#settings-status", Static)
        assert "xdg-open" in str(status.render())
        assert status.has_class("-error")
