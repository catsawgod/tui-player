"""Обложки: достаём картинку из тегов (ffmpeg) и рисуем её ANSI-блоками (viu)."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from rich.text import Text


def cache_dir() -> Path:
    path = Path.home() / ".cache" / "tui-player"
    path.mkdir(parents=True, exist_ok=True)
    return path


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

    if target.exists():
        return target
    if shutil.which("ffmpeg") is None:
        return None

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
            str(target),
        ],
        capture_output=True,
    )
    if result.returncode != 0 or not target.exists() or target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        return None
    return target


@lru_cache(maxsize=48)
def _render(cover: str, width: int, height: int) -> str:
    # viu даёт более приятные полублоки с truecolor.
    viu = shutil.which("viu")
    if viu:
        result = subprocess.run(
            [viu, "--blocks", "--width", str(width), "--height", str(height), cover],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.rstrip("\n")

    # Фолбэк, если viu не установлен или не справился.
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
