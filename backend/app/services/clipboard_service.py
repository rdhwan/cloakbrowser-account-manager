"""Clipboard read/write via xclip on a given DISPLAY."""
from __future__ import annotations

import asyncio
import logging

logger = logging.getLogger("cloakbrowser.clipboard")

MAX_PAYLOAD = 1_048_576  # 1 MB


async def read_clipboard(display: int) -> str:
    env = {"DISPLAY": f":{display}"}
    try:
        proc = await asyncio.wait_for(
            asyncio.create_subprocess_exec(
                "xclip", "-o", "-selection", "clipboard",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**__import__("os").environ, **env},
            ),
            timeout=3.0,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=3.0)
        text = stdout.decode("utf-8", errors="replace")
        if len(text) > MAX_PAYLOAD:
            raise ValueError("Clipboard payload exceeds 1 MB limit")
        return text
    except asyncio.TimeoutError:
        logger.warning("read_clipboard timeout display=%d", display)
        raise


async def write_clipboard(display: int, text: str) -> None:
    if len(text.encode()) > MAX_PAYLOAD:
        raise ValueError("Clipboard payload exceeds 1 MB limit")
    env = {"DISPLAY": f":{display}"}
    try:
        proc = await asyncio.wait_for(
            asyncio.create_subprocess_exec(
                "xclip", "-i", "-selection", "clipboard",
                stdin=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**__import__("os").environ, **env},
            ),
            timeout=3.0,
        )
        await asyncio.wait_for(proc.communicate(text.encode()), timeout=3.0)
    except asyncio.TimeoutError:
        logger.warning("write_clipboard timeout display=%d", display)
        raise
