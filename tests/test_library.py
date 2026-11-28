from __future__ import annotations

from pathlib import Path

from tui_player.library import is_audio, load_track, scan


def test_is_audio():
    assert is_audio(Path("song.mp3"))
    assert is_audio(Path("song.FLAC"))
    assert not is_audio(Path("song.txt"))


def test_load_track_falls_back_to_filename(tmp_path: Path):
    broken = tmp_path / "My Song.mp3"
    broken.write_bytes(b"not a real mp3")
    track = load_track(broken)
    assert track.path == broken
    assert track.display_title == "My Song"
    assert track.display_artist == "Unknown artist"
    assert track.duration == 0.0


def test_scan_recurses(tmp_path: Path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "track.opus").write_bytes(b"")
    (tmp_path / "root.ogg").write_bytes(b"")
    tracks = scan(tmp_path)
    assert {t.path.name for t in tracks} == {"track.opus", "root.ogg"}


def test_scan_single_file(tmp_path: Path):
    track = tmp_path / "x.wav"
    track.write_bytes(b"")
    assert [t.path for t in scan(track)] == [track]
