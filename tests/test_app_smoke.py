from __future__ import annotations

from pathlib import Path

from tui_player.app import PlayerApp, format_time
from tui_player.library import Track


class FakePlayer:
    """Заглушка mpv: запоминает команды, но не трогает звук."""

    def __init__(self) -> None:
        self.loaded: list[str] = []
        self.paused = False
        self.seeks: list[float] = []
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
        title = app.query_one("#title")
        assert "First" in str(title.render())
        assert "Artist A" in str(app.query_one("#artist").render())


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


async def test_empty_library(tmp_path: Path):
    player = FakePlayer()
    app = PlayerApp([], player=player)

    async with app.run_test() as pilot:
        await pilot.pause()
        assert "No audio files found" in str(app.query_one("#title").render())
