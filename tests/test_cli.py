from __future__ import annotations

from pathlib import Path

from tui_player.__main__ import collect_tracks, uri_to_path


def test_uri_to_path_plain(tmp_path: Path):
    target = tmp_path / "song.mp3"
    assert uri_to_path(str(target)) == target


def test_uri_to_path_file_uri(tmp_path: Path):
    target = tmp_path / "a b.mp3"
    uri = "file://" + str(target).replace(" ", "%20")
    assert uri_to_path(uri) == target


def test_collect_single_file(tmp_path: Path):
    track = tmp_path / "song.mp3"
    track.write_bytes(b"")
    tracks = collect_tracks([str(track)])
    assert len(tracks) == 1
    assert tracks[0].path == track
    assert tracks[0].display_title == "song"


def test_collect_folder(tmp_path: Path):
    (tmp_path / "one.mp3").write_bytes(b"")
    (tmp_path / "two.flac").write_bytes(b"")
    (tmp_path / "notes.txt").write_text("not audio")
    tracks = collect_tracks([str(tmp_path)])
    assert [t.path.name for t in tracks] == ["one.mp3", "two.flac"]


def test_collect_ignores_missing_arguments(tmp_path: Path):
    # Несуществующий путь не должен ронять запуск.
    assert collect_tracks([str(tmp_path / "nope.mp3")]) == []
