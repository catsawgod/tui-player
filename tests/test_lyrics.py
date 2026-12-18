from __future__ import annotations

from pathlib import Path

import pytest

from tui_player import lyrics
from tui_player.library import Track

SAMPLE = """[ar:Klaus Veen]
[ti:Poison]
[offset:500]
[00:06.14] Girl I must-
[00:08.15]
[00:38.44][00:39.00] It's drivin' me out of my mind
"""


def make_track(tmp_path: Path, **kwargs) -> Track:
    path = tmp_path / "Poison.mp3"
    path.write_bytes(b"")
    data = {
        "path": path,
        "title": "Poison",
        "artist": "Klaus Veen",
        "album": "Lekker Setje Beats",
        "duration": 191.8,
    }
    data.update(kwargs)
    return Track(**data)


def test_parse_lrc_with_offset_and_multiple_stamps():
    lines = lyrics.parse_lrc(SAMPLE)

    assert [line.text for line in lines] == [
        "Girl I must-",
        "",
        "It's drivin' me out of my mind",
        "It's drivin' me out of my mind",
    ]
    assert lines[0].time == pytest.approx(6.64)
    assert lines[1].time == pytest.approx(8.65)
    assert lines[2].time == pytest.approx(38.94)
    assert lines[3].time == pytest.approx(39.5)


def test_parse_lrc_ignores_metadata_and_garbage():
    lines = lyrics.parse_lrc(
        "[ar:Artist]\n[ti:Title]\nnot a timestamp\n[00:01.2] one\n[xx:yy] bad\n"
    )
    assert [(line.time, line.text) for line in lines] == [(1.2, "one")]


def test_parse_lrc_empty_input():
    assert lyrics.parse_lrc("") == []


def test_cache_key_is_stable_for_same_tags(tmp_path: Path):
    first = make_track(tmp_path)
    second = Track(
        path=tmp_path / "other.mp3",
        title="Poison",
        artist="Klaus Veen",
        album="Lekker Setje Beats",
        duration=191.8,
    )
    assert lyrics.cache_key(first) == lyrics.cache_key(second)


def test_cache_key_falls_back_to_path_without_tags(tmp_path: Path):
    first = make_track(tmp_path, title="", artist="", album="")
    second = make_track(tmp_path, title="", artist="", album="")
    second.path = tmp_path / "second.mp3"
    assert lyrics.cache_key(first) != lyrics.cache_key(second)


def test_sidecar_has_priority(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    track.path.with_suffix(".lrc").write_text("[00:01.00] local\n", encoding="utf-8")
    monkeypatch.setattr(lyrics, "cache_dir", lambda: tmp_path)
    monkeypatch.setattr(
        lyrics, "fetch_synced", lambda _track: pytest.fail("network must not run")
    )

    lines = lyrics.load_lyrics(track)
    assert [(line.time, line.text) for line in lines] == [(1.0, "local")]


def test_cache_used_before_network(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    monkeypatch.setattr(lyrics, "cache_dir", lambda: tmp_path)
    lyrics.cache_path(track).write_text("[00:02.00] cached\n", encoding="utf-8")
    monkeypatch.setattr(
        lyrics, "fetch_synced", lambda _track: pytest.fail("network must not run")
    )

    lines = lyrics.load_lyrics(track)
    assert [(line.time, line.text) for line in lines] == [(2.0, "cached")]


def test_network_result_is_cached(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    monkeypatch.setattr(lyrics, "cache_dir", lambda: tmp_path)
    calls = []

    def fake_fetch(_track):
        calls.append(1)
        return "[00:03.00] network\n"

    monkeypatch.setattr(lyrics, "fetch_synced", fake_fetch)

    first = lyrics.load_lyrics(track)
    second = lyrics.load_lyrics(track)

    assert [(line.time, line.text) for line in first] == [(3.0, "network")]
    assert second == first
    assert len(calls) == 1
    assert lyrics.cache_path(track).is_file()


def test_refresh_bypasses_cache(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    monkeypatch.setattr(lyrics, "cache_dir", lambda: tmp_path)
    lyrics.cache_path(track).write_text("[00:02.00] old\n", encoding="utf-8")
    monkeypatch.setattr(
        lyrics, "fetch_synced", lambda _track: "[00:04.00] new\n"
    )

    lines = lyrics.load_lyrics(track, refresh=True)
    assert [(line.time, line.text) for line in lines] == [(4.0, "new")]


def test_disabled_env_skips_lookup(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    monkeypatch.setenv("TUI_PLAYER_NO_LYRICS", "1")
    monkeypatch.setattr(
        lyrics, "fetch_synced", lambda _track: pytest.fail("network must not run")
    )
    assert lyrics.enabled() is False
    assert lyrics.load_lyrics(track) == []


def test_no_match_returns_empty(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    monkeypatch.setattr(lyrics, "cache_dir", lambda: tmp_path)
    monkeypatch.setattr(lyrics, "fetch_synced", lambda _track: None)

    assert lyrics.load_lyrics(track) == []
    assert not lyrics.cache_path(track).exists()


def test_fetch_uses_get_with_duration():
    calls = []

    def fake_get(path, params):
        calls.append((path, params))
        return 200, {"syncedLyrics": "[00:01.00] hit", "instrumental": False}

    track = Track(
        path=Path("/tmp/Poison.mp3"),
        title="Poison",
        artist="Klaus Veen",
        album="Lekker Setje Beats",
        duration=191.8,
    )
    lyrics._get_json = fake_get  # type: ignore[assignment]
    try:
        assert lyrics.fetch_synced(track) == "[00:01.00] hit"
    finally:
        del lyrics._get_json

    assert calls == [
        (
            "/api/get",
            {
                "track_name": "Poison",
                "artist_name": "Klaus Veen",
                "album_name": "Lekker Setje Beats",
                "duration": "192",
            },
        )
    ]


def test_fetch_falls_back_to_search():
    calls = []

    def fake_get(path, params):
        calls.append(path)
        if path == "/api/get":
            return 404, None
        return 200, [
            {
                "trackName": "Poison",
                "artistName": "Klaus Veen",
                "duration": 100.0,
                "syncedLyrics": "[00:01.00] wrong",
                "instrumental": False,
            },
            {
                "trackName": "Poison",
                "artistName": "Klaus Veen",
                "duration": 192.0,
                "syncedLyrics": "[00:02.00] right",
                "instrumental": False,
            },
        ]

    track = Track(
        path=Path("/tmp/Poison.mp3"),
        title="Poison",
        artist="Klaus Veen",
        album="",
        duration=191.8,
    )
    lyrics._get_json = fake_get  # type: ignore[assignment]
    try:
        assert lyrics.fetch_synced(track) == "[00:02.00] right"
    finally:
        del lyrics._get_json

    assert calls == ["/api/get", "/api/search"]


def test_fetch_instrumental_stops_without_search():
    calls = []

    def fake_get(path, params):
        calls.append(path)
        return 200, {"instrumental": True, "syncedLyrics": None}

    track = Track(
        path=Path("/tmp/Poison.mp3"),
        title="Poison",
        artist="Klaus Veen",
        duration=190.0,
    )
    lyrics._get_json = fake_get  # type: ignore[assignment]
    try:
        assert lyrics.fetch_synced(track) is None
    finally:
        del lyrics._get_json

    assert calls == ["/api/get"]


def test_pick_best_requires_matching_artist_and_synced(tmp_path: Path):
    track = make_track(tmp_path, duration=100.0)
    records = [
        {
            "trackName": "Poison",
            "artistName": "Other",
            "duration": 100.0,
            "syncedLyrics": "[00:01.00] wrong artist",
        },
        {
            "trackName": "Poison",
            "artistName": "Klaus Veen",
            "duration": 100.0,
            "syncedLyrics": None,
        },
        {
            "trackName": "Poison",
            "artistName": "Klaus Veen",
            "duration": 104.0,
            "syncedLyrics": "[00:01.00] too far",
        },
        {
            "trackName": "Poison",
            "artistName": "Klaus Veen",
            "duration": 101.0,
            "syncedLyrics": "[00:02.00] best",
        },
    ]

    assert lyrics.pick_best(records, track) is records[3]


def test_pick_best_returns_none_without_candidates(tmp_path: Path):
    track = make_track(tmp_path)
    assert lyrics.pick_best([], track) is None
    assert lyrics.pick_best("nope", track) is None
