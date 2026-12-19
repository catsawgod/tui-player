"""Пользовательская конфигурация: config.toml (тема, футер) и keys.toml."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from textual.binding import Binding, BindingError

from .themes import DEFAULT_ACCENT, DEFAULT_BACKGROUND, normalize_color

APP_DIR_NAME = "tui-player"
CONFIG_FILENAME = "config.toml"
KEYS_FILENAME = "keys.toml"

# Действие → клавиша по умолчанию. Порядок задаёт порядок в keys.toml и футере.
DEFAULT_KEYS: dict[str, str] = {
    "toggle_pause": "space",
    "seek_back": "left",
    "seek_forward": "right",
    "seek_back_long": "shift+left",
    "seek_forward_long": "shift+right",
    "next_track": "n",
    "prev_track": "p",
    "toggle_lyrics": "1",
    "toggle_frame": "2",
    "refresh_lyrics": "L",
    "open_settings": "s",
    "quit": "q",
}


@dataclass
class AppConfig:
    """Настройки плеера, сохраняемые в config.toml."""

    accent: str = DEFAULT_ACCENT
    background: str = DEFAULT_BACKGROUND
    footer: bool = False


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".config"
    return root / APP_DIR_NAME


def config_path() -> Path:
    return config_dir() / CONFIG_FILENAME


def keys_path() -> Path:
    return config_dir() / KEYS_FILENAME


def load_config(path: Path | None = None) -> tuple[AppConfig, list[str]]:
    """Читает config.toml; при ошибках возвращает значения по умолчанию."""
    cfg = AppConfig()
    warnings: list[str] = []
    target = path or config_path()
    if not target.exists():
        return cfg, warnings

    try:
        data = tomllib.loads(target.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        return cfg, [f"config.toml: {error}"]

    theme = data.get("theme")
    if theme is not None:
        if not isinstance(theme, dict):
            warnings.append("config.toml: [theme] must be a table")
        else:
            for attr, label in (
                ("accent", "accent"),
                ("background", "background"),
            ):
                if attr not in theme:
                    continue
                value = theme[attr]
                try:
                    setattr(cfg, attr, normalize_color(value))
                except ValueError:
                    warnings.append(
                        f"config.toml: theme.{label} must be #rrggbb"
                    )

    ui = data.get("ui")
    if ui is not None:
        if not isinstance(ui, dict):
            warnings.append("config.toml: [ui] must be a table")
        elif "footer" in ui:
            value = ui["footer"]
            if isinstance(value, bool):
                cfg.footer = value
            else:
                warnings.append("config.toml: ui.footer must be true or false")

    return cfg, warnings


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Атомарно сохраняет config.toml (цвета проверяются)."""
    accent = normalize_color(config.accent)
    background = normalize_color(config.background)
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    text = (
        "[theme]\n"
        f'accent = "{accent}"\n'
        f'background = "{background}"\n'
        "\n"
        "[ui]\n"
        f"footer = {'true' if config.footer else 'false'}\n"
    )
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(target)


def keys_to_toml(keys: dict[str, str] | None = None) -> str:
    """Текст keys.toml с комментарием и секцией [keys]."""
    mapping = keys or DEFAULT_KEYS
    lines = [
        "# Горячие клавиши tui-player: действие = \"клавиша\".",
        "# После правки нажмите Apply в меню настроек (шестерёнка или s).",
        "",
        "[keys]",
    ]
    lines.extend(f'{action} = "{mapping[action]}"' for action in DEFAULT_KEYS)
    return "\n".join(lines) + "\n"


def ensure_keys_file(path: Path | None = None) -> Path:
    """Создаёт keys.toml со значениями по умолчанию, если файла ещё нет."""
    target = path or keys_path()
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(keys_to_toml(), encoding="utf-8")
    return target


def _valid_key(key: str, action: str) -> bool:
    try:
        bindings = list(Binding.make_bindings([Binding(key, action, "test")]))
    except (BindingError, ValueError):
        return False
    return bool(bindings)


def load_keys(path: Path | None = None) -> tuple[dict[str, str], list[str]]:
    """Читает keys.toml; отсутствующие/битые биндинги заменяет дефолтными."""
    target = path or keys_path()
    mapping = dict(DEFAULT_KEYS)
    warnings: list[str] = []

    try:
        ensure_keys_file(target)
        data = tomllib.loads(target.read_text(encoding="utf-8"))
    except OSError as error:
        return mapping, [f"keys.toml: {error}"]
    except tomllib.TOMLDecodeError as error:
        return mapping, [f"keys.toml: {error}"]

    table = data.get("keys")
    if not isinstance(table, dict):
        return mapping, ["keys.toml: missing [keys] table"]

    for action, value in table.items():
        if action not in DEFAULT_KEYS:
            warnings.append(f"keys.toml: unknown action {action!r} ignored")
            continue
        if not isinstance(value, str) or not value.strip():
            warnings.append(
                f"keys.toml: {action} must be a non-empty key string"
            )
            continue
        key = value.strip()
        if not _valid_key(key, action):
            warnings.append(f"keys.toml: invalid key {key!r} for {action}")
            continue
        mapping[action] = key

    # Предупреждаем о дублях, но оставляем файл как есть — Textual выберет первый.
    owners: dict[str, str] = {}
    for action in DEFAULT_KEYS:
        for part in mapping[action].split(","):
            key = part.strip()
            if not key:
                continue
            if key in owners and owners[key] != action:
                warnings.append(
                    f"keys.toml: key {key!r} is bound to both "
                    f"{owners[key]} and {action}"
                )
            else:
                owners[key] = action

    return mapping, warnings
