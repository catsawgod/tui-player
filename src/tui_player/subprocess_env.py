"""Окружение для системных процессов, запускаемых из приложения."""

from __future__ import annotations

import os
import sys

_PYI_VARS = (
    "_MEIPASS2",
    "_PYI_APPLICATION_HOME_DIR",
    "_PYI_ARCHIVE_FILE",
    "_PYI_LINUX_PROCESS_NAME",
    "_PYI_PARENT_PROCESS_LEVEL",
    "_PYI_SPLASH_IPC",
)


def external_env() -> dict[str, str]:
    """Копия окружения без библиотек PyInstaller в LD_LIBRARY_PATH.

    PyInstaller добавляет каталог _internal в LD_LIBRARY_PATH. Системные
    программы (mpv, cava, xdg-open) тогда берут встроенный libstdc++ и могут
    не запуститься на дистрибутивах с более новыми системными библиотеками.
    """
    env = os.environ.copy()
    for name in _PYI_VARS:
        env.pop(name, None)

    bundle = getattr(sys, "_MEIPASS", None)
    if not bundle:
        return env
    bundle_path = os.path.realpath(bundle)
    raw = env.get("LD_LIBRARY_PATH")
    if raw is None:
        return env

    kept: list[str] = []
    for entry in raw.split(os.pathsep):
        if entry and os.path.realpath(entry) != bundle_path:
            kept.append(entry)
    if kept:
        env["LD_LIBRARY_PATH"] = os.pathsep.join(kept)
    else:
        env.pop("LD_LIBRARY_PATH", None)
    return env
