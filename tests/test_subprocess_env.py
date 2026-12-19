from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tui_player.subprocess_env import external_env


def test_external_env_keeps_normal_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", None, raising=False)
    monkeypatch.setenv("TUI_PLAYER_TEST", "1")

    env = external_env()

    assert env["TUI_PLAYER_TEST"] == "1"
    assert "LD_LIBRARY_PATH" not in env


def test_external_env_removes_bundle_from_ld_library_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle = tmp_path / "_internal"
    bundle.mkdir()
    extra = tmp_path / "extra"
    extra.mkdir()
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv(
        "LD_LIBRARY_PATH", os.pathsep.join([str(bundle), str(extra)])
    )
    monkeypatch.setenv("_PYI_ARCHIVE_FILE", "player")

    env = external_env()

    assert env["LD_LIBRARY_PATH"] == str(extra)
    assert "_PYI_ARCHIVE_FILE" not in env


def test_external_env_drops_empty_ld_library_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle = tmp_path / "_internal"
    bundle.mkdir()
    link = tmp_path / "bundle-link"
    link.symlink_to(bundle)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", str(link))

    env = external_env()

    assert "LD_LIBRARY_PATH" not in env
