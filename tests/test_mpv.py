from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

from tui_player.mpv import MpvError, MpvPlayer

FAKE_MPV = """\
#!@PYTHON@
import os
import socket
import sys
import time

mode = os.environ.get("FAKE_MPV_MODE", "ok")
env_out = os.environ.get("FAKE_MPV_ENV_OUT")
if env_out:
    with open(env_out, "w", encoding="utf-8") as handle:
        for key, value in sorted(os.environ.items()):
            print(f"{key}={value}", file=handle)
path = next(
    arg.split("=", 1)[1]
    for arg in sys.argv
    if arg.startswith("--input-ipc-server=")
)

if mode == "fail":
    print("fake mpv: cannot open audio device", file=sys.stderr, flush=True)
    sys.exit(3)

if mode == "nosock":
    print("fake mpv: stuck before creating socket", file=sys.stderr, flush=True)
    time.sleep(30)
    sys.exit(0)

if mode == "slow":
    time.sleep(0.25)

server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
server.bind(path)
server.listen(1)
conn, _ = server.accept()
time.sleep(30)
"""


@pytest.fixture
def fake_mpv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "mpv"
    script.write_text(
        FAKE_MPV.replace("@PYTHON@", sys.executable), encoding="utf-8"
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ.get('PATH', '')}")
    runtime = tmp_path / "run"
    runtime.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    return bin_dir


async def test_missing_mpv_gives_clear_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    player = MpvPlayer()

    with pytest.raises(MpvError) as info:
        await player.start()

    assert "не установлен" in str(info.value)
    assert "mpv" in info.value.detail
    assert player.socket_path is None


async def test_mpv_exit_is_reported_immediately(fake_mpv: Path, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_MPV_MODE", "fail")
    player = MpvPlayer()
    started = time.monotonic()

    with pytest.raises(MpvError) as info:
        await player.start()

    elapsed = time.monotonic() - started
    assert elapsed < 2.0
    assert str(info.value) == "mpv не запустился"
    assert "код выхода 3" in info.value.detail
    assert "cannot open audio device" in info.value.detail
    assert not player.running


async def test_slow_mpv_start_succeeds(fake_mpv: Path, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_MPV_MODE", "slow")
    player = MpvPlayer()

    await player.start()

    assert player.running
    assert player.socket_path is not None
    assert player.socket_path.exists()
    await player.close()
    assert not player.running
    assert not player.socket_path.exists()


async def test_mpv_does_not_inherit_pyinstaller_library_path(
    fake_mpv: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle = tmp_path / "_internal"
    bundle.mkdir()
    out = tmp_path / "mpv-env.txt"
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", str(bundle))
    monkeypatch.setenv("FAKE_MPV_ENV_OUT", str(out))
    monkeypatch.setenv("FAKE_MPV_MODE", "slow")
    player = MpvPlayer()

    await player.start()
    try:
        env_lines = out.read_text(encoding="utf-8").splitlines()
        assert not any(line.startswith("LD_LIBRARY_PATH=") for line in env_lines)
    finally:
        await player.close()


async def test_mpv_timeout_includes_stderr_and_cleans_up(
    fake_mpv: Path, monkeypatch
) -> None:
    monkeypatch.setenv("FAKE_MPV_MODE", "nosock")
    monkeypatch.setenv("TUI_PLAYER_MPV_TIMEOUT", "0.3")
    player = MpvPlayer()
    started = time.monotonic()

    with pytest.raises(MpvError) as info:
        await player.start()

    elapsed = time.monotonic() - started
    assert 0.25 <= elapsed < 3.0
    assert "сокет не появился" in str(info.value)
    assert "stuck before creating socket" in info.value.detail
    assert not player.running


async def test_invalid_runtime_dir_falls_back(fake_mpv: Path, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "missing"))
    monkeypatch.setenv("FAKE_MPV_MODE", "slow")
    player = MpvPlayer()

    await player.start()

    assert player.socket_path is not None
    assert player.socket_path.parent in {
        Path("/tmp"),
        Path(tempfile.gettempdir()),
    }
    await player.close()
