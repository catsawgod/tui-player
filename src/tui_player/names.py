"""Форматирование строки «ТРЕК - ИСПОЛНИТЕЛЬ».

Без ASCII-арта: обычный жирный верхний регистр. Трек белый, исполнитель серый.
"""

from __future__ import annotations

from rich.text import Text

TRACK_COLOR = "#ffffff"
ARTIST_COLOR = "#8f8f8f"
SEPARATOR = " - "
ELLIPSIS = "…"


def names_text(
    track: str,
    artist: str,
    width: int,
    *,
    track_color: str = TRACK_COLOR,
    artist_color: str = ARTIST_COLOR,
) -> Text:
    """Одна строка «ТРЕК - ИСПОЛНИТЕЛЬ», обрезанная по ширине."""
    if width <= 0:
        return Text("")

    track = track.strip()
    artist = artist.strip()
    if not track and not artist:
        return Text("")

    if artist:
        label = f"{track.upper()}{SEPARATOR}{artist.upper()}"
    else:
        label = track.upper()

    if len(label) > width:
        label = ELLIPSIS[:width] if width <= 1 else label[: width - 1] + ELLIPSIS

    text = Text()
    if artist and SEPARATOR in label:
        before, _, after = label.partition(SEPARATOR)
        text.append(before, style=f"bold {track_color}")
        text.append(SEPARATOR, style=f"bold {artist_color}")
        text.append(after, style=f"bold {artist_color}")
    else:
        text.append(label, style=f"bold {track_color}")
    return text
