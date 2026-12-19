"""Точка входа: разбор аргументов и запуск приложения."""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import __version__
from .library import Track, is_audio, load_track, scan

DEFAULT_DIRS = ("Музыка", "Music", "Загрузки", "Downloads")

USAGE = """TUI Music — минималистичный аудиоплеер для терминала.

Использование:
  player [ПАПКА | ФАЙЛ ...]

Без аргументов открывает первую существующую папку из ~/Музыка, ~/Music,
~/Загрузки или ~/Downloads.
"""


def cli_message(arguments: list[str]) -> str | None:
    """Обрабатывает --version/--help до запуска Textual-приложения."""
    if not arguments:
        return None
    if arguments[0] in ("--version", "-V"):
        return f"tui-player {__version__}"
    if arguments[0] in ("--help", "-h"):
        return USAGE.rstrip()
    return None


def uri_to_path(argument: str) -> Path:
    """Принимает обычный путь или file:// URI (так делают файловые менеджеры)."""
    if argument.startswith("file://"):
        parsed = urlparse(argument)
        return Path(unquote(parsed.path))
    return Path(argument).expanduser()


def default_music_dir() -> Path:
    candidates = [Path.home() / name for name in DEFAULT_DIRS]
    for folder in candidates:
        if folder.is_dir() and any(
            child.is_file() and is_audio(child) for child in folder.iterdir()
        ):
            return folder
    for folder in candidates:
        if folder.is_dir():
            return folder
    return Path.cwd()


def collect_tracks(arguments: list[str]) -> list[Track]:
    """Собирает треки из файлов, папок или значения по умолчанию."""
    files: list[Path] = []
    folders: list[Path] = []

    for argument in arguments:
        path = uri_to_path(argument)
        if path.is_dir():
            folders.append(path)
        elif path.is_file():
            files.append(path)

    if files:
        # Один файл — играем соседей из его папки (next/prev по папке),
        # но выбранный в проводнике файл всегда идёт первым.
        if len(files) == 1 and not folders and is_audio(files[0]):
            chosen = files[0].resolve()
            siblings = scan(files[0].parent)
            first = [track for track in siblings if track.path.resolve() == chosen]
            rest = [track for track in siblings if track.path.resolve() != chosen]
            if first:
                return first + rest
        return [load_track(path) for path in files if is_audio(path)]
    if folders:
        return scan(folders[0])
    if arguments:
        # Аргументы были, но ни один путь не существует: не подменяем папку.
        return []
    return scan(default_music_dir())


def main(argv: list[str] | None = None) -> None:
    arguments = list(sys.argv[1:] if argv is None else argv)
    message = cli_message(arguments)
    if message is not None:
        print(message)
        return

    from .app import PlayerApp

    tracks = collect_tracks(arguments)
    PlayerApp(tracks).run()


if __name__ == "__main__":
    main()
