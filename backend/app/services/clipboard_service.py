"""Clipboard read/write via xclip on a given DISPLAY."""
from __future__ import annotations

import asyncio
import logging
import os

logger = logging.getLogger("cloakbrowser.clipboard")

MAX_PAYLOAD = 1_048_576  # 1 MB

# Keep xclip alive per display — it must stay running to serve paste requests
_xclip_procs: dict[int, asyncio.subprocess.Process] = {}

async def read_clipboard(display: int) -> str:
    env = {**os.environ, "DISPLAY": f":{display}"}
    proc = await asyncio.create_subprocess_exec(
        "xclip", "-selection", "clipboard", "-o",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        logger.warning("read_clipboard timeout display=%d", display)
        return ""
    if proc.returncode != 0:
        return ""
    text = stdout[:MAX_PAYLOAD].decode("utf-8", errors="replace")
    return text

async def write_clipboard(display: int, text: str) -> None:
    if len(text.encode()) > MAX_PAYLOAD:
        raise ValueError("Clipboard payload exceeds 1 MB limit")

    # Kill previous xclip for this display (it stays alive to serve paste)
    old = _xclip_procs.pop(display, None)
    if old and old.returncode is None:
        old.kill()
        await old.wait()

    env = {**os.environ, "DISPLAY": f":{display}"}
    proc = await asyncio.create_subprocess_exec(
        "xclip", "-selection", "clipboard",
        stdin=asyncio.subprocess.PIPE,
        env=env,
    )
    # Write stdin then close it — xclip reads it and stays alive as clipboard owner
    assert proc.stdin is not None
    proc.stdin.write(text.encode())
    await proc.stdin.drain()
    proc.stdin.close()

    # ponytail: don't await proc — xclip must stay alive to serve paste requests
    _xclip_procs[display] = proc
