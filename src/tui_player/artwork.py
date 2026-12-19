"""Обложки: извлекаем встроенные картинки из тегов и рисуем их ANSI-блоками."""

from __future__ import annotations

import base64
import hashlib
import io
import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import mutagen
from mutagen.flac import Picture
from PIL import Image
from rich.text import Text

from .subprocess_env import external_env


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".cache"
    path = root / "tui-player"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _looks_like_image(data: bytes) -> bool:
    return (
        data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"\xff\xd8\xff")
        or data.startswith(b"GIF8")
        or (data.startswith(b"RIFF") and data[8:12] == b"WEBP")
        or data.startswith(b"BM")
    )


def _id3_pictures(tags) -> list[bytes]:
    try:
        frames = list(tags.getall("APIC"))
    except Exception:
        return []
    # Сначала лицевая обложка (тип 3), затем остальные.
    frames.sort(key=lambda frame: 0 if getattr(frame, "type", 0) == 3 else 1)
    return [bytes(frame.data) for frame in frames if getattr(frame, "data", None)]


def _mp4_pictures(tags) -> list[bytes]:
    try:
        covers = tags.get("covr")
    except Exception:
        return []
    if not covers:
        return []
    if isinstance(covers, (bytes, bytearray)):
        covers = [covers]
    return [bytes(cover) for cover in covers if cover]


def _vorbis_pictures(tags) -> list[bytes]:
    result: list[bytes] = []
    for key in ("metadata_block_picture", "METADATA_BLOCK_PICTURE"):
        try:
            values = tags.get(key) or []
        except Exception:
            continue
        if isinstance(values, (str, bytes, bytearray)):
            values = [values]
        for raw in values:
            if isinstance(raw, str):
                raw = raw.encode("ascii", "ignore")
            try:
                decoded = base64.b64decode(raw)
            except Exception:
                continue
            try:
                result.append(bytes(Picture(decoded).data))
            except Exception:
                # Некоторые теги хранят уже готовые байты картинки.
                if _looks_like_image(decoded):
                    result.append(decoded)
    return result


def _embedded_pictures(track_path: Path) -> list[bytes]:
    """Достаёт встроенные обложки из тегов через mutagen."""
    try:
        audio = mutagen.File(track_path)
    except Exception:
        return []
    if audio is None:
        return []

    pictures: list[bytes] = []
    for picture in getattr(audio, "pictures", None) or []:
        data = getattr(picture, "data", None)
        if data:
            pictures.append(bytes(data))

    tags = getattr(audio, "tags", None)
    if tags is not None:
        pictures.extend(_id3_pictures(tags))
        pictures.extend(_mp4_pictures(tags))
        pictures.extend(_vorbis_pictures(tags))

    unique: list[bytes] = []
    seen: set[bytes] = set()
    for data in pictures:
        if data and data not in seen:
            seen.add(data)
            unique.append(data)
    return unique


def _write_cover_png(data: bytes, target: Path) -> bool:
    """Проверяет картинку через Pillow и сохраняет её в PNG-кэш."""
    temp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            if image.mode in ("RGBA", "LA") or "transparency" in image.info:
                rgba = image.convert("RGBA")
                background = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
                background.alpha_composite(rgba)
                rgb = background.convert("RGB")
            else:
                rgb = image.convert("RGB")
            rgb.save(temp, format="PNG")
        temp.replace(target)
        return True
    except Exception:
        temp.unlink(missing_ok=True)
        return False


def _extract_with_ffmpeg(track_path: Path, target: Path) -> Path | None:
    """Необязательный fallback для форматов, которые не разобрал mutagen."""
    if shutil.which("ffmpeg") is None:
        return None
    temp = target.with_name(f"{target.name}.{os.getpid()}.ffmpeg.png")
    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(track_path),
                "-map",
                "0:v:0",
                "-frames:v",
                "1",
                str(temp),
            ],
            capture_output=True,
            env=external_env(),
        )
        if result.returncode != 0 or not temp.exists() or temp.stat().st_size == 0:
            temp.unlink(missing_ok=True)
            return None
        temp.replace(target)
        return target
    except OSError:
        temp.unlink(missing_ok=True)
        return None


def extract_cover(track_path: Path) -> Path | None:
    """Извлекает встроенную обложку в PNG-кэш. Возвращает путь или None."""
    try:
        stat = track_path.stat()
    except OSError:
        return None

    key = hashlib.sha1(
        f"{track_path}:{stat.st_mtime_ns}:{stat.st_size}".encode()
    ).hexdigest()[:16]
    target = cache_dir() / f"{key}.png"

    if target.exists() and target.stat().st_size > 0:
        return target

    for data in _embedded_pictures(track_path):
        if _write_cover_png(data, target):
            return target

    return _extract_with_ffmpeg(track_path, target)


def _composite_on_black(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
        background.alpha_composite(rgba)
        return background.convert("RGB")
    return image.convert("RGB")


def _render_pillow(cover: str, width: int, height: int) -> str:
    """Рисует обложку полублоками ▀ с truecolor через Pillow."""
    target_width = max(1, width)
    target_height = max(1, height * 2)
    with Image.open(cover) as image:
        image.load()
        rgb = _composite_on_black(image)
        rgb.thumbnail(
            (target_width, target_height),
            Image.Resampling.LANCZOS,
        )
        canvas = Image.new("RGB", (target_width, target_height), (0, 0, 0))
        offset = (
            (target_width - rgb.width) // 2,
            (target_height - rgb.height) // 2,
        )
        canvas.paste(rgb, offset)
        pixels = canvas.load()

    lines: list[str] = []
    for row in range(max(1, height)):
        parts: list[str] = []
        top_row = row * 2
        bottom_row = top_row + 1
        for column in range(target_width):
            top = pixels[column, top_row]
            bottom = pixels[column, bottom_row]
            parts.append(
                f"\x1b[38;2;{top[0]};{top[1]};{top[2]}m"
                f"\x1b[48;2;{bottom[0]};{bottom[1]};{bottom[2]}m▀"
            )
        lines.append("".join(parts) + "\x1b[0m")
    return "\n".join(lines)


@lru_cache(maxsize=48)
def _render(cover: str, width: int, height: int) -> str:
    # Основной путь — собственный рендер на Pillow, без внешних программ.
    try:
        rendered = _render_pillow(cover, width, height)
        if rendered:
            return rendered
    except Exception:
        pass

    # Необязательные внешние fallback'и, если они установлены.
    viu = shutil.which("viu")
    if viu:
        result = subprocess.run(
            [viu, "--blocks", "--width", str(width), "--height", str(height), cover],
            capture_output=True,
            text=True,
            env=external_env(),
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.rstrip("\n")

    chafa = shutil.which("chafa")
    if chafa:
        result = subprocess.run(
            [
                chafa,
                "--format",
                "symbols",
                "--colors",
                "full",
                "--size",
                f"{width}x{height}",
                cover,
            ],
            capture_output=True,
            text=True,
            env=external_env(),
        )
        if result.returncode == 0:
            return result.stdout.rstrip("\n")

    return ""


def render_ansi(cover: Path | None, width: int, height: int) -> Text | None:
    """Готовит Rich Text с ANSI-блоками обложки нужного размера."""
    if cover is None or width < 4 or height < 2:
        return None
    raw = _render(str(cover), width, height)
    if not raw:
        return None
    return Text.from_ansi(raw)
