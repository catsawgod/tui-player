"""Асинхронный клиент mpv через JSON IPC (unix-сокет)."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path


class MpvError(RuntimeError):
    pass


class MpvPlayer:
    """Запускает mpv без окна и управляет им строчками JSON."""

    def __init__(self) -> None:
        self._proc: asyncio.subprocess.Process | None = None
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._reader_task: asyncio.Task | None = None
        self._pending: dict[int, asyncio.Future] = {}
        self._next_id = 1
        self.socket_path: Path | None = None

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    async def start(self) -> None:
        if self.running:
            return

        runtime = Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir()))
        self.socket_path = runtime / f"tui-player-{os.getuid()}.sock"
        self.socket_path.unlink(missing_ok=True)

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
            stderr=asyncio.subprocess.DEVNULL,
        )

        for _ in range(100):
            if self.socket_path.exists():
                try:
                    self._reader, self._writer = await asyncio.open_unix_connection(
                        str(self.socket_path)
                    )
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    pass
            await asyncio.sleep(0.05)
        else:
            await self.close()
            raise MpvError("mpv не запустился: сокет не появился")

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
        if self.socket_path is not None:
            self.socket_path.unlink(missing_ok=True)
