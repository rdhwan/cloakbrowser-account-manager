"""BrowserManager — launch/stop/track CloakBrowser instances per account."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from cloakbrowser import launch_persistent_context_async  # type: ignore[import-untyped]

from app.core.config import settings

logger = logging.getLogger("cloakbrowser.browser")


# ---------------------------------------------------------------------------
# Data transfer objects
# ---------------------------------------------------------------------------


@dataclass
class CloakProfileData:
    proxy: str | None
    user_data_dir: str | None
    user_agent: str | None
    launch_args: list[str]
    # fingerprint
    fingerprint_seed: int | None = None
    platform: str = "windows"
    gpu_vendor: str | None = None
    gpu_renderer: str | None = None
    hardware_concurrency: int | None = None
    # display
    screen_width: int = 1920
    screen_height: int = 768
    # locale/tz
    locale: str | None = None
    timezone: str | None = None
    # humanize
    humanize: bool = True
    human_preset: str = "default"
    # launch
    headless: bool = False
    # features
    geoip: bool = True
    clipboard_sync: bool = True
    color_scheme: str = "light"
    # navigation
    start_url: str | None = None


@dataclass
class RuntimeState:
    pid: int
    display: int
    cdp_port: int
    vnc_port: int
    context: Any = field(default=None, repr=False)  # BrowserContext
    timer: asyncio.TimerHandle | None = field(default=None, repr=False)
    timeout_seconds: int = field(default=0)
    vnc_proc: subprocess.Popen | None = field(
        default=None, repr=False
    )  # None = we didn't spawn it


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------


def _normalize_proxy(raw: str) -> str:
    """Convert common proxy formats to http://user:pass@host:port."""
    if "://" in raw:
        return raw  # already has scheme
    parts = raw.split(":")
    if len(parts) == 4:
        # host:port:user:pass
        host, port, user, pw = parts
        return f"http://{user}:{pw}@{host}:{port}"
    if len(parts) == 2:
        # host:port
        return f"http://{raw}"
    return raw


def _validate_proxy(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https", "socks5"):
        raise ValueError(f"Unsupported proxy scheme: {parsed.scheme!r}")
    if not parsed.hostname:
        raise ValueError(f"Proxy missing hostname: {url!r}")
    if not parsed.port:
        raise ValueError(f"Proxy missing port: {url!r}")


def _init_profile_defaults(user_data_dir: str) -> None:
    """Write default bookmarks (detection test sites) on first launch only."""
    default_dir = Path(user_data_dir) / "Default"
    default_dir.mkdir(parents=True, exist_ok=True)
    bookmarks_path = default_dir / "Bookmarks"
    if bookmarks_path.exists():
        return
    ts = str(int(time.time() * 1_000_000))
    _id = 1

    def bm(name: str, url: str) -> dict:
        nonlocal _id
        _id += 1
        return {
            "type": "url",
            "id": str(_id),
            "name": name,
            "url": url,
            "date_added": ts,
        }

    def folder(name: str, children: list) -> dict:
        nonlocal _id
        _id += 1
        return {
            "type": "folder",
            "id": str(_id),
            "name": name,
            "children": children,
            "date_added": ts,
            "date_modified": ts,
        }

    bookmarks = {
        "checksum": "",
        "roots": {
            "bookmark_bar": {
                "type": "folder",
                "id": "1",
                "name": "Bookmarks bar",
                "date_added": ts,
                "date_modified": ts,
                "children": [
                    folder(
                        "Detection Tests",
                        [
                            bm(
                                "Rebrowser Bot Detector",
                                "https://bot-detector.rebrowser.net/",
                            ),
                            bm("Incolumitas", "https://bot.incolumitas.com/"),
                            bm("SannySort", "https://bot.sannysoft.com/"),
                            bm(
                                "BrowserScan Bot",
                                "https://www.browserscan.net/bot-detection",
                            ),
                            bm(
                                "FingerprintJS Demo",
                                "https://demo.fingerprint.com/web-scraping",
                            ),
                            bm("Pixelscan", "https://pixelscan.net/fingerprint-check"),
                            bm("CreepJS", "https://abrahamjuliot.github.io/creepjs/"),
                            bm("fingerprint-scan", "https://fingerprint-scan.com/"),
                            bm(
                                "DeviceInfo Bot",
                                "https://deviceandbrowserinfo.com/are_you_a_bot",
                            ),
                        ],
                    ),
                    folder(
                        "Fingerprint",
                        [
                            bm("BrowserLeaks", "https://browserleaks.com/"),
                            bm("IPLeak", "https://ipleak.net/"),
                            bm("Cover Your Tracks", "https://coveryourtracks.eff.org/"),
                            bm("WhatIsMyBrowser", "https://www.whatismybrowser.com/"),
                            bm("AmIUnique", "https://amiunique.org/fingerprint"),
                        ],
                    ),
                    folder(
                        "Captcha",
                        [
                            bm(
                                "reCAPTCHA v2", "https://2captcha.com/demo/recaptcha-v2"
                            ),
                            bm(
                                "reCAPTCHA v3", "https://2captcha.com/demo/recaptcha-v3"
                            ),
                            bm(
                                "Turnstile",
                                "https://peet.ws/turnstile-test/non-interactive.html",
                            ),
                        ],
                    ),
                ],
            },
            "other": {
                "type": "folder",
                "id": "2",
                "name": "Other bookmarks",
                "children": [],
            },
            "synced": {
                "type": "folder",
                "id": "3",
                "name": "Mobile bookmarks",
                "children": [],
            },
        },
    }
    bookmarks_path.write_text(json.dumps(bookmarks, indent=2))


def _cleanup_stale_locks(user_data_dir: str) -> None:
    """Remove Chromium singleton lock files left by crashed sessions."""
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        try:
            Path(user_data_dir, name).unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass


def _get_browser_pid(display: int) -> int | None:
    """Best-effort: find cloakbrowser pid on this display."""
    try:
        result = subprocess.run(
            ["pgrep", "-f", f"--remote-debugging-port=.*DISPLAY=:{display}"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        # fallback: just find any cloakbrowser process
        if not result.stdout.strip():
            result = subprocess.run(
                ["pgrep", "-n", "cloakbrowser"],
                capture_output=True,
                text=True,
                timeout=3,
            )
        pids = [int(p) for p in result.stdout.strip().split() if p.isdigit()]
        return pids[0] if pids else None
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------------
# BrowserManager
# ---------------------------------------------------------------------------


class BrowserManager:
    _CDP_POOL = set(range(5100, 5200))
    _DISPLAY_POOL = set(range(100, 200))

    def __init__(self) -> None:
        self._states: dict[UUID, RuntimeState] = {}
        self._lock = asyncio.Lock()
        self._cdp_pool = set(self._CDP_POOL)
        self._display_pool = set(self._DISPLAY_POOL)
        self._pending: set[UUID] = (
            set()
        )  # bug3: guard concurrent start() for same account

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def start(self, account_id: UUID, profile: CloakProfileData) -> RuntimeState:
        """Launch CloakBrowser + KasmVNC for an account. Idempotent."""
        async with self._lock:
            if account_id in self._states:
                return self._states[account_id]
            # bug3: block concurrent start() for same account before state is written
            if account_id in self._pending:
                raise RuntimeError("Browser start already in progress for this account")
            self._pending.add(account_id)

            if not self._cdp_pool or not self._display_pool:
                self._pending.discard(account_id)
                raise RuntimeError("No free CDP/display slots")

            display = min(self._display_pool)
            cdp_port = min(self._cdp_pool)
            vnc_port = 6100 + (display - 100)

            self._display_pool.discard(display)
            self._cdp_pool.discard(cdp_port)

        try:
            vnc_proc = await self._start_vnc(display, vnc_port, profile)
            pid, ctx = await self._start_browser(account_id, profile, display, cdp_port)

            state = RuntimeState(
                pid=pid,
                display=display,
                cdp_port=cdp_port,
                vnc_port=vnc_port,
                context=ctx,
                vnc_proc=vnc_proc,
            )
            async with self._lock:
                self._states[account_id] = state
                self._pending.discard(account_id)
            logger.info(
                "Started account=%s display=%d cdp=%d vnc=%d",
                account_id,
                display,
                cdp_port,
                vnc_port,
            )
            return state
        except Exception:
            async with self._lock:
                self._pending.discard(account_id)
                self._display_pool.add(display)
                self._cdp_pool.add(cdp_port)
            raise

    async def stop(self, account_id: UUID) -> None:
        """Stop browser + VNC for account. Non-raising."""
        async with self._lock:
            state = self._states.pop(account_id, None)
            if state is None:
                return
            if state.timer:
                state.timer.cancel()
            self._display_pool.add(state.display)
            self._cdp_pool.add(state.cdp_port)

        try:
            if state.context is not None:
                await state.context.close()
        except Exception as exc:  # noqa: BLE001
            logger.warning("context.close error account=%s: %s", account_id, exc)

        # bug1/bug2: only kill Xvnc if we spawned it (vnc_proc is not None)
        if state.vnc_proc is not None:
            try:
                state.vnc_proc.terminate()
                await asyncio.sleep(0.3)
                if state.vnc_proc.poll() is None:
                    state.vnc_proc.kill()
            except Exception as exc:  # noqa: BLE001
                logger.warning("stop vnc error account=%s: %s", account_id, exc)

    def get_status(self, account_id: UUID) -> str:
        state = self._states.get(account_id)
        if state is None:
            return "stopped"
        # Primary: check context is still open
        if state.context is not None:
            try:
                # BrowserContext.pages is a sync property; non-empty means alive
                _ = state.context.pages
                return "running"
            except Exception:
                pass
        # Fallback: OS-level pid check
        try:
            os.kill(state.pid, 0)
            return "running"
        except (ProcessLookupError, PermissionError):
            self._display_pool.add(state.display)
            self._cdp_pool.add(state.cdp_port)
            del self._states[account_id]
            return "stopped"

    def get_state(self, account_id: UUID) -> RuntimeState | None:
        # ponytail: no liveness probe here — races with start(). Dead state cleaned by stop() or next start().
        return self._states.get(account_id)

    # ------------------------------------------------------------------
    # Orphan cleanup
    # ------------------------------------------------------------------

    async def cleanup_orphans(self) -> None:
        """Kill stale Xvnc/cloakbrowser from previous crashes."""
        try:
            subprocess.run(
                ["pkill", "-f", r"Xvnc :[0-9]"], capture_output=True, timeout=5
            )
            # ponytail: anchor to binary path — bare "cloakbrowser" matches project dir in cmdline
            subprocess.run(
                ["pkill", "-f", r"/\.cloakbrowser/"], capture_output=True, timeout=5
            )
            logger.info("Orphan cleanup done")
        except FileNotFoundError:
            pass

    # ------------------------------------------------------------------
    # Idle timer
    # ------------------------------------------------------------------

    def set_idle_timer(self, account_id: UUID, timeout_seconds: int) -> None:
        state = self._states.get(account_id)
        if state is None:
            return
        if state.timer:
            state.timer.cancel()
            state.timer = None
        if timeout_seconds <= 0:
            return
        state.timeout_seconds = timeout_seconds
        loop = asyncio.get_event_loop()
        state.timer = loop.call_later(
            timeout_seconds,
            lambda: asyncio.ensure_future(self.stop(account_id)),
        )

    def reset_idle_timer(self, account_id: UUID) -> None:  # type: ignore[override]
        state = self._states.get(account_id)
        if state is None or state.timeout_seconds <= 0:
            return
        self.set_idle_timer(account_id, state.timeout_seconds)

    async def stop_all(self) -> None:
        for account_id in list(self._states.keys()):
            await self.stop(account_id)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _start_vnc(
        self, display: int, ws_port: int, profile: CloakProfileData
    ) -> subprocess.Popen | None:
        # bug2: attach to existing Xvnc rather than spawning a second one
        result = subprocess.run(
            ["pgrep", "-f", f"Xvnc :{display}"], capture_output=True, text=True
        )
        if result.returncode == 0:
            logger.info("Xvnc already running on :%d — attaching", display)
            return None  # we don't own it; stop() will leave it alone

        xvnc_bin = shutil.which("Xvnc") or "Xvnc"
        httpd_dir = "/usr/share/kasmvnc/www"
        w = profile.screen_width or 1366
        h = profile.screen_height or 768
        geometry = f"{w}x{h}"
        cmd = [
            xvnc_bin,
            f":{display}",
            "-websocketPort",
            str(ws_port),
            "-rfbport",
            "-1",
            "-geometry",
            geometry,
            "-depth",
            "24",
            "-SecurityTypes",
            "None",
            "-DisableBasicAuth",
            "-interface",
            "127.0.0.1",
            "-AlwaysShared",
            "-httpd",
            httpd_dir,
        ]
        log_path = f"/tmp/xvnc-{display}.log"
        with open(log_path, "w") as lf:
            proc = subprocess.Popen(cmd, stdout=lf, stderr=lf)
        await asyncio.sleep(1.2)  # let Xvnc bind
        if proc.poll() is not None:
            raise RuntimeError(f"Xvnc died immediately on :{display}")
        return proc

    async def _start_browser(
        self,
        account_id: UUID,
        profile: CloakProfileData,
        display: int,
        cdp_port: int,
    ) -> tuple[int, Any]:

        user_data_dir = (
            profile.user_data_dir or f"{settings.DATA_DIR}/profiles/{account_id}"
        )
        Path(user_data_dir).mkdir(parents=True, exist_ok=True)
        _init_profile_defaults(user_data_dir)
        _cleanup_stale_locks(user_data_dir)

        proxy = None
        if profile.proxy:
            proxy = _normalize_proxy(profile.proxy)
            _validate_proxy(proxy)

        viewport = {
            "width": profile.screen_width or 1920,
            "height": profile.screen_height or 768,
        }

        extra_args = list(profile.launch_args or [])
        extra_args.append(f"--remote-debugging-port={cdp_port}")
        if profile.fingerprint_seed:
            extra_args.append(f"--fingerprint={profile.fingerprint_seed}")
        if profile.platform:
            extra_args.append(f"--fingerprint-platform={profile.platform}")
        if profile.gpu_vendor:
            extra_args.append(f"--fingerprint-gpu-vendor={profile.gpu_vendor}")
        if profile.gpu_renderer:
            extra_args.append(f"--fingerprint-gpu-renderer={profile.gpu_renderer}")
        if profile.hardware_concurrency:
            extra_args.append(
                f"--fingerprint-hardware-concurrency={profile.hardware_concurrency}"
            )

        env = {**os.environ, "DISPLAY": f":{display}"}

        logger.info(
            "Launching browser account=%s display=:%d cdp_port=%d proxy=%s start_url=%s args=%s",
            account_id,
            display,
            cdp_port,
            proxy,
            profile.start_url,
            extra_args,
        )

        ctx = await launch_persistent_context_async(
            user_data_dir=user_data_dir,
            headless=profile.headless,
            proxy=proxy,
            args=extra_args,
            user_agent=profile.user_agent or None,
            viewport=viewport,
            locale=profile.locale or None,
            timezone=profile.timezone or None,
            color_scheme=profile.color_scheme or "light",
            geoip=profile.geoip,
            humanize=profile.humanize,
            human_preset=profile.human_preset or "default",
            env=env,
        )

        # Get PID from browser process — use cdp_port as proxy pid if unavailable
        pid = _get_browser_pid(display) or os.getpid()
        logger.info(
            "Browser launched account=%s pid=%d pages=%d",
            account_id,
            pid,
            len(ctx.pages),
        )

        if profile.start_url:
            try:
                page = ctx.pages[0] if ctx.pages else await ctx.new_page()
                logger.info(
                    "Navigating start_url account=%s url=%s",
                    account_id,
                    profile.start_url,
                )
                await page.goto(
                    profile.start_url, wait_until="domcontentloaded", timeout=15000
                )
                logger.info(
                    "start_url loaded account=%s url=%s", account_id, profile.start_url
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "start_url goto failed account=%s url=%s: %s",
                    account_id,
                    profile.start_url,
                    exc,
                )

        return pid, ctx
