"""Асинхронный клиент mpv через JSON IPC (unix-сокет)."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import IO

from .subprocess_env import external_env

MPV_START_TIMEOUT = 15.0
MPV_POLL_INTERVAL = 0.05
STDERR_TAIL_LIMIT = 4096


class MpvError(RuntimeError):
    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail


class MpvPlayer:
    """Запускает mpv без окна и управляет им строчками JSON."""

    def __init__(self) -> None:
        self._proc: asyncio.subprocess.Process | None = None
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._reader_task: asyncio.Task | None = None
        self._pending: dict[int, asyncio.Future] = {}
        self._next_id = 1
        self._stderr_file: IO[bytes] | None = None
        self.socket_path: Path | None = None

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    def _socket_path(self) -> Path:
        """Короткий путь к сокету в доступном на запись каталоге."""
        name = f"tui-player-{os.getuid()}.sock"
        candidates: list[Path] = []
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if runtime:
            candidates.append(Path(runtime) / name)
        candidates.append(Path(tempfile.gettempdir()) / name)
        candidates.append(Path("/tmp") / name)
        for path in candidates:
            parent = path.parent
            try:
                if (
                    parent.is_dir()
                    and os.access(parent, os.W_OK | os.X_OK)
                    and len(os.fsencode(path)) < 100
                ):
                    return path
            except OSError:
                continue
        return Path("/tmp") / f"tp-{os.getuid()}.sock"

    @staticmethod
    def _start_timeout() -> float:
        raw = os.environ.get("TUI_PLAYER_MPV_TIMEOUT")
        if raw:
            try:
                value = float(raw)
            except ValueError:
                pass
            else:
                if value > 0:
                    return value
        return MPV_START_TIMEOUT

    def _stderr_tail(self) -> str:
        file = self._stderr_file
        if file is None:
            return ""
        try:
            file.flush()
            file.seek(0)
            data = file.read()[-STDERR_TAIL_LIMIT:]
        except (OSError, ValueError):
            return ""
        lines = [
            line.strip()
            for line in data.decode("utf-8", errors="replace").splitlines()
            if line.strip()
        ]
        if not lines:
            return ""
        return " | ".join(lines[-2:])[:300]

    async def start(self) -> None:
        if self.running:
            return
        if self._proc is not None or self._stderr_file is not None:
            await self.close()

        if shutil.which("mpv") is None:
            raise MpvError(
                "mpv не установлен",
                "Установи пакет mpv: sudo apt install mpv",
            )

        self.socket_path = self._socket_path()
        self.socket_path.unlink(missing_ok=True)
        self._stderr_file = tempfile.TemporaryFile(mode="w+b")
        try:
            self._proc = await asyncio.create_subprocess_exec(
                "mpv",
                "--idle=yes",
                "--no-video",
                "--no-terminal",
                "--really-quiet",
                "--audio-display=no",
                "--force-window=no",
                f"--input-ipc-server={self.socket_path}",
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=self._stderr_file,
                env=external_env(),
            )
        except OSError as error:
            await self.close()
            raise MpvError("mpv не запустился", str(error)) from error

        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._start_timeout()
        while True:
            if self.socket_path.exists():
                try:
                    self._reader, self._writer = await asyncio.open_unix_connection(
                        str(self.socket_path)
                    )
                    break
                except OSError:
                    pass

            if self._proc is not None and self._proc.returncode is not None:
                code = self._proc.returncode
                tail = self._stderr_tail()
                await self.close()
                detail = f"код выхода {code}"
                if tail:
                    detail = f"{detail}: {tail}"
                raise MpvError("mpv не запустился", detail)

            if loop.time() >= deadline:
                tail = self._stderr_tail()
                await self.close()
                detail = tail or "сокет не появился; проверь запуск: mpv --version"
                raise MpvError("mpv не запустился: сокет не появился", detail)

            await asyncio.sleep(MPV_POLL_INTERVAL)

        self._reader_task = asyncio.create_task(self._read_loop())

    async def _read_loop(self) -> None:
        assert self._reader is not None
        while True:
            try:
                line = await self._reader.readline()
            except (asyncio.CancelledError, ConnectionError):
                break
            if not line:
                break
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            request_id = message.get("request_id")
            future = self._pending.pop(request_id, None)
            if future is not None and not future.done():
                future.set_result(message)

    async def command(self, *args, timeout: float = 5.0):
        if not self.running:
            await self.start()
        assert self._writer is not None

        request_id = self._next_id
        self._next_id += 1
        future = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future

        payload = json.dumps({"command": list(args), "request_id": request_id})
        self._writer.write((payload + "\n").encode())
        await self._writer.drain()

        message = await asyncio.wait_for(future, timeout)
        error = message.get("error")
        if error not in (None, "success"):
            raise MpvError(str(error))
        return message.get("data")

    async def get_property(self, name: str):
        return await self.command("get_property", name)

    async def try_get_property(self, name: str, default=None):
        try:
            return await self.get_property(name)
        except (MpvError, asyncio.TimeoutError):
            return default

    async def load(self, path: Path | str) -> None:
        await self.command("loadfile", str(path), "replace")

    async def set_pause(self, value: bool) -> None:
        await self.command("set_property", "pause", bool(value))

    async def toggle_pause(self) -> bool:
        paused = bool(await self.try_get_property("pause", False))
        await self.set_pause(not paused)
        return not paused

    async def seek(self, seconds: float) -> None:
        await self.command("seek", float(seconds), "relative")

    async def seek_absolute(self, seconds: float) -> None:
        await self.command("seek", float(seconds), "absolute")

    async def close(self) -> None:
        if self._reader_task is not None:
            self._reader_task.cancel()
            self._reader_task = None
        if self._writer is not None:
            try:
                self._writer.close()
            except Exception:
                pass
            self._writer = None
        if self._proc is not None and self._proc.returncode is None:
            self._proc.terminate()
            try:
                await asyncio.wait_for(self._proc.wait(), 2.0)
            except asyncio.TimeoutError:
                self._proc.kill()
        self._proc = None
        if self._stderr_file is not None:
            try:
                self._stderr_file.close()
            except OSError:
                pass
            self._stderr_file = None
        if self.socket_path is not None:
            self.socket_path.unlink(missing_ok=True)
