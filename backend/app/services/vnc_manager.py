"""VNC display allocation and lifecycle management (ported from examples/)."""
from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
from dataclasses import dataclass

logger = logging.getLogger("cloakbrowser.vnc")


@dataclass
class VNCInstance:
    display: int
    ws_port: int
    process: subprocess.Popen | None = None


class VncManager:
    BASE_DISPLAY = 100
    BASE_WS_PORT = 6100

    def __init__(self) -> None:
        self._allocated: dict[int, VNCInstance] = {}
        self._lock = asyncio.Lock()

    async def allocate(self) -> tuple[int, int]:
        """Returns (display_number, ws_port)."""
        async with self._lock:
            display = self.BASE_DISPLAY
            while display in self._allocated:
                display += 1
            ws_port = self.BASE_WS_PORT + (display - self.BASE_DISPLAY)
            self._allocated[display] = VNCInstance(display=display, ws_port=ws_port)
            return display, ws_port

    async def start_vnc(
        self,
        display: int,
        ws_port: int,
        width: int = 1280,
        height: int = 720,
    ) -> subprocess.Popen:
        xvnc_bin = shutil.which("Xvnc") or "Xvnc"
        httpd_dir = "/usr/share/kasmvnc/www"
        cmd = [
            xvnc_bin,
            f":{display}",
            "-websocketPort", str(ws_port),
            "-rfbport", "-1",
            "-geometry", f"{width}x{height}",
            "-depth", "24",
            "-SecurityTypes", "None",
            "-DisableBasicAuth",
            "-interface", "127.0.0.1",
            "-AlwaysShared",
            "-frameRate", "5",
            # ponytail: frameRate=5 caps idle encode cost; raise if VNC feels choppy
            "-httpd", httpd_dir,
        ]
        log_path = f"/tmp/xvnc-{display}.log"
        log_file = open(log_path, "w")  # noqa: WPS515
        proc = subprocess.Popen(cmd, stdout=log_file, stderr=log_file)
        log_file.close()
        async with self._lock:
            self._allocated[display].process = proc
        # Wait briefly for Xvnc to be ready
        await asyncio.sleep(1.0)
        logger.info("Xvnc started display=%d ws_port=%d pid=%d", display, ws_port, proc.pid)
        return proc

    async def stop_vnc(self, display: int) -> None:
        async with self._lock:
            instance = self._allocated.pop(display, None)
        if instance and instance.process:
            try:
                instance.process.terminate()
                await asyncio.sleep(0.5)
                if instance.process.poll() is None:
                    instance.process.kill()
            except ProcessLookupError:
                pass
        logger.info("Xvnc stopped display=%d", display)

    async def release(self, display: int) -> None:
        await self.stop_vnc(display)

    async def stop_all(self) -> None:
        async with self._lock:
            displays = list(self._allocated.keys())
        for d in displays:
            await self.stop_vnc(d)

    async def cleanup_stale(self) -> None:
        try:
            subprocess.run(["pkill", "-f", r"Xvnc :[0-9]"], capture_output=True)
            logger.info("Cleaned stale Xvnc processes")
        except FileNotFoundError:
            pass

    def get_ws_port(self, display: int) -> int | None:
        inst = self._allocated.get(display)
        return inst.ws_port if inst else None
