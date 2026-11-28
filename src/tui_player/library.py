"""Сканирование папок и чтение метаданных аудиофайлов."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import mutagen

AUDIO_EXTENSIONS = {
    ".mp3",
    ".flac",
    ".ogg",
    ".oga",
    ".opus",
    ".m4a",
    ".m4b",
    ".aac",
    ".wav",
    ".wma",
    ".aiff",
    ".aif",
}

UNKNOWN_ARTIST = "Unknown artist"


@dataclass
class Track:
    path: Path
    title: str = ""
    artist: str = ""
    album: str = ""
    duration: float = 0.0
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def display_title(self) -> str:
        return self.title or self.path.stem

    @property
    def display_artist(self) -> str:
        return self.artist or UNKNOWN_ARTIST


def _first(value) -> str:
    """mutagen отдаёт список значений; берём первое непустое."""
    if not value:
        return ""
    if isinstance(value, (list, tuple)):
        for item in value:
            if item:
                return str(item)
        return ""
    return str(value)


def load_track(path: Path) -> Track:
    """Читает теги и длительность одного файла, без падений на битых файлах."""
    title = artist = album = ""
    duration = 0.0

    try:
        audio = mutagen.File(path, easy=True)
        if audio is not None:
            tags = audio.tags or {}
            title = _first(tags.get("title"))
            artist = _first(tags.get("artist"))
            album = _first(tags.get("album"))
            info = getattr(audio, "info", None)
            if info is not None:
                duration = float(getattr(info, "length", 0.0) or 0.0)
    except Exception:
        # Битый или неподдерживаемый файл: играем как есть, без тегов.
        pass

    return Track(
        path=path,
        title=title or path.stem,
        artist=artist,
        album=album,
        duration=duration,
    )


def is_audio(path: Path) -> bool:
    return path.suffix.lower() in AUDIO_EXTENSIONS


def scan(folder: Path) -> list[Track]:
    """Рекурсивно собирает аудиофайлы из папки и читает их теги."""
    folder = Path(folder).expanduser()
    if folder.is_file():
        return [load_track(folder)] if is_audio(folder) else []

    found: list[Path] = []
    for path in sorted(folder.rglob("*")):
        if path.is_file() and is_audio(path):
            found.append(path)
    return [load_track(path) for path in found]
