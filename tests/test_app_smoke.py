from __future__ import annotations

from pathlib import Path

from tui_player.app import NamesArt, PlayerApp, ProgressLine, format_time
from tui_player.library import Track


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

    async def set_pause(self, value: bool) -> None:
        self.paused = value

    async def toggle_pause(self) -> bool:
        self.paused = not self.paused
        return self.paused

    async def seek(self, seconds: float) -> None:
        self.seeks.append(seconds)

    async def seek_absolute(self, seconds: float) -> None:
        self.absolute_seeks.append(seconds)

    async def try_get_property(self, name, default=None):
        if name == "time-pos":
            return self.position
        if name == "duration":
            return self.duration
        if name == "eof-reached":
            return self.eof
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


async def test_theme_is_bratty(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.theme == "bratty"


async def test_vertical_layout_order(tmp_path: Path):
    app = PlayerApp(make_tracks(tmp_path), player=FakePlayer())
    async with app.run_test(size=(100, 40)) as pilot:
        await pilot.pause()
        main = app.query_one("#main")
        assert [child.id for child in main.children] == [
            "cover-row",
            "names",
            "album",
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

    for size in ((140, 40), (80, 24)):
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
    async with app.run_test(size=(100, 40)) as pilot:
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

    async with app.run_test(size=(120, 40)) as pilot:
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
