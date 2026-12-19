from __future__ import annotations

from pathlib import Path

from tui_player.__main__ import collect_tracks, cli_message, main, uri_to_path


def test_cli_version():
    assert cli_message(["--version"]) == "tui-player 0.1.1"


def test_cli_help_contains_usage():
    text = cli_message(["--help"])
    assert text is not None
    assert "Использование:" in text
    assert "player" in text


def test_main_prints_version_without_starting_app(capsys):
    main(["--version"])
    assert capsys.readouterr().out.strip() == "tui-player 0.1.1"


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


def test_collect_single_file_keeps_selected_first(tmp_path: Path):
    first = tmp_path / "a.mp3"
    second = tmp_path / "b.mp3"
    (tmp_path / "cover.jpg").write_bytes(b"")
    first.write_bytes(b"")
    second.write_bytes(b"")

    tracks = collect_tracks([str(second)])
    assert [t.path.name for t in tracks] == ["b.mp3", "a.mp3"]


def test_collect_multiple_files_keeps_given_order(tmp_path: Path):
    first = tmp_path / "a.mp3"
    second = tmp_path / "b.mp3"
    extra = tmp_path / "c.mp3"
    for path in (first, second, extra):
        path.write_bytes(b"")

    tracks = collect_tracks([str(second), str(first)])
    assert [t.path.name for t in tracks] == ["b.mp3", "a.mp3"]
