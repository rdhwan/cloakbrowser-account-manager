"""BrowserManager — launch/stop/track CloakBrowser instances per account."""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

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
    platform: str = "windows"       # Platform enum value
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
    human_preset: str = "default"   # HumanPreset enum value
    # launch
    headless: bool = False
    # features
    geoip: bool = True
    clipboard_sync: bool = True
    color_scheme: str = "light"     # ColorScheme enum value


@dataclass
class RuntimeState:
    pid: int
    display: int
    cdp_port: int
    vnc_port: int
    context: Any = field(default=None, repr=False)          # BrowserContext
    timer: asyncio.TimerHandle | None = field(default=None, repr=False)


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
            capture_output=True, text=True, timeout=3,
        )
        # fallback: just find any cloakbrowser process
        if not result.stdout.strip():
            result = subprocess.run(
                ["pgrep", "-n", "cloakbrowser"],
                capture_output=True, text=True, timeout=3,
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

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def start(self, account_id: UUID, profile: CloakProfileData) -> RuntimeState:
        """Launch CloakBrowser + KasmVNC for an account. Idempotent."""
        async with self._lock:
            if account_id in self._states:
                return self._states[account_id]

            if not self._cdp_pool or not self._display_pool:
                raise RuntimeError("No free CDP/display slots")

            display = min(self._display_pool)
            cdp_port = min(self._cdp_pool)
            vnc_port = 6100 + (display - 100)

            self._display_pool.discard(display)
            self._cdp_pool.discard(cdp_port)

        try:
            await self._start_vnc(display, vnc_port, profile)
            pid, ctx = await self._start_browser(account_id, profile, display, cdp_port)

            state = RuntimeState(
                pid=pid,
                display=display,
                cdp_port=cdp_port,
                vnc_port=vnc_port,
                context=ctx,
            )
            async with self._lock:
                self._states[account_id] = state
            logger.info(
                "Started account=%s display=%d cdp=%d vnc=%d",
                account_id, display, cdp_port, vnc_port,
            )
            return state
        except Exception:
            async with self._lock:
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

        try:
            subprocess.run(["pkill", "-f", f":{state.display}"], capture_output=True, timeout=5)
            await asyncio.sleep(0.3)
            subprocess.run(["pkill", "-9", "-f", f":{state.display}"], capture_output=True, timeout=5)
        except Exception as exc:  # noqa: BLE001
            logger.warning("stop error account=%s: %s", account_id, exc)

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
        return self._states.get(account_id)

    # ------------------------------------------------------------------
    # Orphan cleanup
    # ------------------------------------------------------------------

    async def cleanup_orphans(self) -> None:
        """Kill stale Xvnc/cloakbrowser from previous crashes."""
        try:
            subprocess.run(["pkill", "-f", r"Xvnc :[0-9]"], capture_output=True, timeout=5)
            # ponytail: anchor to binary path — bare "cloakbrowser" matches project dir in cmdline
            subprocess.run(["pkill", "-f", r"/\.cloakbrowser/"], capture_output=True, timeout=5)
            logger.info("Orphan cleanup done")
        except FileNotFoundError:
            pass

    # ------------------------------------------------------------------
    # Idle timer
    # ------------------------------------------------------------------

    def set_idle_timer(self, account_id: UUID, timeout_seconds: int) -> None:
        if timeout_seconds <= 0:
            return
        state = self._states.get(account_id)
        if state is None:
            return
        if state.timer:
            state.timer.cancel()
        loop = asyncio.get_event_loop()
        state.timer = loop.call_later(
            timeout_seconds,
            lambda: asyncio.ensure_future(self.stop(account_id)),
        )

    def reset_idle_timer(self, account_id: UUID, timeout_seconds: int) -> None:
        self.set_idle_timer(account_id, timeout_seconds)

    async def stop_all(self) -> None:
        for account_id in list(self._states.keys()):
            await self.stop(account_id)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _start_vnc(self, display: int, ws_port: int, profile: CloakProfileData) -> None:
        xvnc_bin = shutil.which("Xvnc") or "Xvnc"
        httpd_dir = "/usr/share/kasmvnc/www"
        w = profile.screen_width or 1366
        h = profile.screen_height or 768
        geometry = f"{w}x{h}"
        cmd = [
            xvnc_bin, f":{display}",
            "-websocketPort", str(ws_port),
            "-rfbport", "-1",
            "-geometry", geometry,
            "-depth", "24",
            "-SecurityTypes", "None",
            "-DisableBasicAuth",
            "-interface", "127.0.0.1",
            "-AlwaysShared",
            "-httpd", httpd_dir,
        ]
        log_path = f"/tmp/xvnc-{display}.log"
        with open(log_path, "w") as lf:
            proc = subprocess.Popen(cmd, stdout=lf, stderr=lf)
        await asyncio.sleep(1.2)  # let Xvnc bind
        if proc.poll() is not None:
            raise RuntimeError(f"Xvnc died immediately on :{display}")

    async def _start_browser(
        self,
        account_id: UUID,
        profile: CloakProfileData,
        display: int,
        cdp_port: int,
    ) -> tuple[int, Any]:
        from cloakbrowser import launch_persistent_context_async  # type: ignore[import-untyped]

        user_data_dir = profile.user_data_dir or f"{settings.DATA_DIR}/profiles/{account_id}"
        Path(user_data_dir).mkdir(parents=True, exist_ok=True)
        _cleanup_stale_locks(user_data_dir)

        proxy = None
        if profile.proxy:
            proxy = _normalize_proxy(profile.proxy)
            _validate_proxy(proxy)

        viewport = {"width": profile.screen_width or 1920, "height": profile.screen_height or 768}

        extra_args = [
            "--disable-infobars",
            "--test-type",          # suppress unsupported-flag warning
            "--use-angle=swiftshader",  # software GL — no GPU in VNC container
            f"--remote-debugging-port={cdp_port}",
            *list(profile.launch_args or []),
        ]
        if profile.fingerprint_seed:
            extra_args.append(f"--fingerprint={profile.fingerprint_seed}")
        if profile.platform:
            extra_args.append(f"--fingerprint-platform={profile.platform}")
        if profile.gpu_vendor:
            extra_args.append(f"--fingerprint-gpu-vendor={profile.gpu_vendor}")
        if profile.gpu_renderer:
            extra_args.append(f"--fingerprint-gpu-renderer={profile.gpu_renderer}")
        if profile.hardware_concurrency:
            extra_args.append(f"--fingerprint-hardware-concurrency={profile.hardware_concurrency}")
        if profile.screen_width:
            extra_args.append(f"--fingerprint-screen-width={profile.screen_width}")
        if profile.screen_height:
            extra_args.append(f"--fingerprint-screen-height={profile.screen_height}")

        env = {**os.environ, "DISPLAY": f":{display}"}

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

        # Wire clipboard sync via init script
        if profile.clipboard_sync:
            await ctx.add_init_script("""
                (() => {
                    let _clip = '';
                    Object.defineProperty(window, '__clipboardText', {
                        get: () => _clip,
                        set: (v) => { _clip = v; navigator.clipboard.writeText(v).catch(() => {}); },
                    });
                })();
            """)

        # Get PID from browser process — use cdp_port as proxy pid if unavailable
        pid = _get_browser_pid(display) or os.getpid()
        return pid, ctx
