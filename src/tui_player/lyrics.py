"""Синхронизированная лирика: локальные LRC, кэш и поиск в LRCLIB."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .library import Track

LRCLIB_BASE = "https://lrclib.net"
USER_AGENT = "tui-player/0.1.0 (local)"
REQUEST_TIMEOUT = 5.0
DURATION_TOLERANCE = 3.0

_TIMESTAMP = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\s*\]$", re.IGNORECASE)
_NON_WORD = re.compile(r"[^\w\s]", re.UNICODE)

# После 429/503 не дёргаем API, пока не истечёт Retry-After.
_blocked_until = 0.0


def enabled() -> bool:
    """Лирику можно полностью отключить переменной окружения."""
    return os.environ.get("TUI_PLAYER_NO_LYRICS", "").strip().lower() not in {
        "1",
        "true",
        "yes",
        "on",
    }


@dataclass(frozen=True)
class LyricLine:
    """Одна строка лирики с временем начала в секундах."""

    time: float
    text: str


def parse_lrc(source: str) -> list[LyricLine]:
    """Разбирает LRC: несколько меток на строку, offset и пустые таймкоды."""
    offset = 0.0
    for raw_line in source.splitlines():
        offset_match = _OFFSET.match(raw_line.strip())
        if offset_match:
            offset = int(offset_match.group(1)) / 1000.0
            break

    lines: list[LyricLine] = []

    for raw_line in source.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if _OFFSET.match(line):
            continue

        stamps = list(_TIMESTAMP.finditer(line))
        if not stamps:
            continue

        text = line[stamps[-1].end() :].strip()
        for match in stamps:
            minutes = int(match.group(1))
            seconds = int(match.group(2))
            fraction = match.group(3) or "0"
            millis = int(fraction) / (10 ** len(fraction))
            stamp = minutes * 60 + seconds + millis
            lines.append(LyricLine(time=max(0.0, stamp + offset), text=text))

    lines.sort(key=lambda item: item.time)
    return lines


def _norm(value: str) -> str:
    value = (value or "").replace("_", " ").casefold()
    return " ".join(_NON_WORD.sub(" ", value).split())


def _same(left: str, right: str) -> bool:
    """Сравнение названий без регистра и пунктуации, с запасом на ремиксы."""
    a, b = _norm(left), _norm(right)
    if not a or not b:
        return False
    if a == b:
        return True
    return min(len(a), len(b)) >= 4 and (a in b or b in a)


def cache_key(track: Track) -> str:
    """Стабильный ключ по тегам и длительности; путь — только как запасной."""
    parts = [
        _norm(track.title),
        _norm(track.artist),
        _norm(track.album),
        str(round(track.duration)) if track.duration > 0 else "0",
    ]
    if not any(parts[:3]):
        parts.append(str(track.path))
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:20]


def cache_dir() -> Path:
    path = Path.home() / ".cache" / "tui-player" / "lyrics"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_path(track: Track) -> Path:
    return cache_dir() / f"{cache_key(track)}.lrc"


def sidecar_path(track: Track) -> Path | None:
    """Ищет `<трек>.lrc` рядом с аудиофайлом."""
    for suffix in (".lrc", ".LRC"):
        candidate = track.path.with_suffix(suffix)
        if candidate.is_file():
            return candidate
    return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _get_json(path: str, params: dict[str, str]) -> tuple[int, Any]:
    """GET с таймаутом и корректной обработкой ошибок; 0 — сеть недоступна."""
    global _blocked_until
    if time.monotonic() < _blocked_until:
        return 0, None

    url = f"{LRCLIB_BASE}{path}?{urlencode(params)}"
    request = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            payload = response.read().decode("utf-8", "replace")
            return getattr(response, "status", 200), json.loads(payload)
    except HTTPError as error:
        if error.code in (429, 503):
            retry_after = error.headers.get("Retry-After", "")
            try:
                delay = float(retry_after)
            except (TypeError, ValueError):
                delay = 5.0
            _blocked_until = time.monotonic() + max(1.0, delay)
        return error.code, None
    except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return 0, None


def pick_best(records: Any, track: Track) -> dict[str, Any] | None:
    """Выбирает ближайший по длительности synced-результат поиска."""
    if not isinstance(records, list):
        return None

    best: dict[str, Any] | None = None
    best_diff = float("inf")

    for record in records:
        if not isinstance(record, dict) or record.get("instrumental"):
            continue

        synced = record.get("syncedLyrics")
        if not isinstance(synced, str) or not synced.strip():
            continue

        title = record.get("trackName") or record.get("name") or ""
        if not _same(str(title), track.title or track.path.stem):
            continue

        artist = record.get("artistName") or ""
        if track.artist and not _same(str(artist), track.artist):
            continue

        if track.duration >= 1:
            duration = record.get("duration")
            if not isinstance(duration, (int, float)):
                continue
            diff = abs(float(duration) - track.duration)
            if diff > DURATION_TOLERANCE:
                continue
        else:
            diff = 0.0

        if diff < best_diff:
            best = record
            best_diff = diff

    return best


def _get_synced(track: Track) -> str | None:
    """Проверяет, что LRCLIB вернул synced-лирику; при 404 идёт в поиск."""
    title = track.title or track.path.stem
    artist = track.artist

    if artist:
        params = {"track_name": title, "artist_name": artist}
        if track.album:
            params["album_name"] = track.album
        if track.duration >= 1:
            params["duration"] = str(int(round(track.duration)))

        status, data = _get_json("/api/get", params)
        if status == 200 and isinstance(data, dict):
            if data.get("instrumental"):
                return None
            synced = data.get("syncedLyrics")
            if isinstance(synced, str) and synced.strip():
                return synced
        elif status == 0:
            return None

    params = {"track_name": title}
    if artist:
        params["artist_name"] = artist

    status, data = _get_json("/api/search", params)
    if status != 200:
        return None

    record = pick_best(data, track)
    if record is None:
        return None
    synced = record.get("syncedLyrics")
    return synced if isinstance(synced, str) and synced.strip() else None


def fetch_synced(track: Track) -> str | None:
    """Возвращает сырой LRC из LRCLIB или None."""
    try:
        return _get_synced(track)
    except Exception:
        # Сеть и чужие ответы не должны ломать плеер.
        return None


def load_lyrics(track: Track, *, refresh: bool = False) -> list[LyricLine]:
    """Сайдкар → кэш → LRCLIB. Возвращает только валидные synced-строки."""
    if not enabled():
        return []

    sidecar = sidecar_path(track)
    if sidecar is not None:
        lines = parse_lrc(_read_text(sidecar))
        if lines:
            return lines

    cached = cache_path(track)
    if refresh:
        cached.unlink(missing_ok=True)
    elif cached.is_file():
        lines = parse_lrc(_read_text(cached))
        if lines:
            return lines
        cached.unlink(missing_ok=True)

    raw = fetch_synced(track)
    if not raw:
        return []

    lines = parse_lrc(raw)
    if lines:
        try:
            cached.write_text(raw, encoding="utf-8")
        except OSError:
            pass
    return lines
