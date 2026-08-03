# Plan 04 — Browser Lifecycle

## Goal

Launch/stop/status API routes wired into `BrowserManager`. Auto-launch on
boot for profiles with `auto_launch=true`. Stale process cleanup on startup.

## Scope

Backend only.

## Steps

### 1. `api/routes/browser.py`

```python
router = APIRouter(tags=["browser"])

@router.post("/accounts/{id}/launch", response_model=BrowserStatusResponse)
async def launch_browser(id: UUID, session: SessionDep, current_user: CurrentUser, bm: BrowserManagerDep) -> Any:
    # 1. Load account + profile (verify owner)
    # 2. If already running: return current status — no-op
    # 3. Decrypt profile.proxy via encryption.decrypt()
    # 4. Set profile.user_data_dir = f"/data/profiles/{id}" if not set, persist
    # 5. await bm.start(profile) → RuntimeState
    # 6. Return BrowserStatusResponse

@router.post("/accounts/{id}/stop", response_model=BrowserStatusResponse)
async def stop_browser(id: UUID, session: SessionDep, current_user: CurrentUser, bm: BrowserManagerDep) -> Any:
    # await bm.stop(id) — non-raising if not running
    # Return BrowserStatusResponse

@router.get("/accounts/{id}/status", response_model=BrowserStatusResponse)
def get_browser_status(id: UUID, session: SessionDep, current_user: CurrentUser, bm: BrowserManagerDep) -> Any:
    # verify account ownership
    # return bm.get_status(id) mapped to BrowserStatusResponse
```

Add to `models.py`:
```python
class BrowserStatus(str, Enum):
    stopped = "stopped"
    starting = "starting"
    running = "running"
    error = "error"

class BrowserStatusResponse(SQLModel):
    account_id: uuid.UUID
    status: BrowserStatus
    cdp_port: int | None = None
    vnc_port: int | None = None
    display: int | None = None
```

`BrowserManagerDep = Annotated[BrowserManager, Depends(get_browser_manager)]`

### 2. `services/browser_manager.py` — full implementation

```python
@dataclass
class RuntimeState:
    pid: int
    display: int
    cdp_port: int
    vnc_port: int
    timer: asyncio.TimerHandle | None = None

class BrowserManager:
    def __init__(self):
        self._states: dict[UUID, RuntimeState] = {}
        self._display_pool: set[int] = set(range(100, 200))  # :100–:199
        self._cdp_pool: set[int] = set(range(5100, 5200))
        self._lock = asyncio.Lock()

    async def cleanup_orphans(self):
        """Kill stale Xvnc/Chrome from prior crash. Called on startup."""
        # scan /tmp/.X*-lock, kill matching Xvnc PIDs
        # ps aux | grep cloakbrowser → kill stray pids
        # remove Singleton lock files in known user_data_dirs

    async def start(self, account_id: UUID, profile: CloakProfile) -> RuntimeState:
        async with self._lock:
            if account_id in self._states:
                return self._states[account_id]
            display = self._display_pool.pop()
            cdp_port = self._cdp_pool.pop()
            try:
                vnc_port = await self._launch_xvnc(display)
                pid = await self._launch_chrome(profile, display, cdp_port)
                state = RuntimeState(pid=pid, display=display, cdp_port=cdp_port, vnc_port=vnc_port)
                self._states[account_id] = state
                return state
            except Exception:
                self._display_pool.add(display)
                self._cdp_pool.add(cdp_port)
                raise  # never leak resources on failure

    async def stop(self, account_id: UUID) -> None:
        async with self._lock:
            state = self._states.pop(account_id, None)
            if state is None:
                return
            if state.timer:
                state.timer.cancel()
            # kill Chrome PID, kill Xvnc by display
            await self._kill_safe(state.pid)
            await self._kill_xvnc(state.display)
            self._display_pool.add(state.display)
            self._cdp_pool.add(state.cdp_port)

    def get_status(self, account_id: UUID) -> BrowserStatus:
        state = self._states.get(account_id)
        if state is None:
            return BrowserStatus.stopped
        # check PID still alive
        try:
            os.kill(state.pid, 0)
            return BrowserStatus.running
        except ProcessLookupError:
            return BrowserStatus.error

    async def _launch_xvnc(self, display: int) -> int:
        """Start KasmVNC Xvnc. Returns WS port."""
        ws_port = 6100 + (display - 100)
        proc = await asyncio.create_subprocess_exec(
            "Xvnc", f":{display}", "-SecurityTypes", "None",
            "-rfbport", str(ws_port), ...
        )
        # ponytail: brief sleep for Xvnc to bind; use poll loop if flaky
        await asyncio.sleep(0.5)
        return ws_port

    async def _launch_chrome(self, profile: CloakProfile, display: int, cdp_port: int) -> tuple[Any, int]:
        """Launch CloakBrowser via cloakbrowser.launch_persistent_context_async."""
        from cloakbrowser import launch_persistent_context_async
        extra_args = _build_fingerprint_args(profile) + [f"--remote-debugging-port={cdp_port}"]
        proxy = encryption.decrypt(profile.proxy) if profile.proxy else None
        context = await launch_persistent_context_async(
            user_data_dir=profile.user_data_dir,
            headless=profile.headless,
            proxy=proxy,
            args=extra_args,
            timezone=profile.timezone or None,
            locale=profile.locale or None,
            humanize=profile.humanize,
            human_preset=profile.human_preset,
            geoip=profile.geoip,
            color_scheme=profile.color_scheme or None,
            user_agent=profile.user_agent or None,
            viewport={"width": profile.screen_width, "height": profile.screen_height},
            env={**os.environ, "DISPLAY": f":{display}"},
        )
        # context.on("close", ...) → auto-cleanup if browser crashes
        pid = context.browser.process.pid  # Playwright exposes underlying PID
        return context, pid
        # ponytail: store context in RuntimeState so screenshot/clipboard can reuse it

    async def _kill_safe(self, pid: int) -> None:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGTERM)
            await asyncio.sleep(0.3)
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
```

### 3. Auto-launch on boot

In `main.py` startup handler:
```python
@app.on_event("startup")
async def startup():
    bm = BrowserManager()
    await bm.cleanup_orphans()
    app.state.browser_manager = bm
    # auto-launch profiles with auto_launch=true
    async with get_async_session() as session:
        profiles = session.exec(
            select(CloakProfile).where(CloakProfile.auto_launch == True)
        ).all()
        for profile in profiles:
            try:
                await bm.start(profile.account_id, profile)
            except Exception as e:
                logger.error(f"Auto-launch failed for {profile.account_id}: {e}")
```

### 4. Idle timer support (for rotation — pre-wired here)

```python
def set_idle_timer(self, account_id: UUID, timeout_seconds: int, loop: asyncio.AbstractEventLoop) -> None:
    state = self._states.get(account_id)
    if state is None or timeout_seconds == 0:
        return
    if state.timer:
        state.timer.cancel()
    state.timer = loop.call_later(
        timeout_seconds,
        lambda: asyncio.ensure_future(self.stop(account_id))
    )

def reset_idle_timer(self, account_id: UUID, timeout_seconds: int) -> None:
    self.set_idle_timer(account_id, timeout_seconds, asyncio.get_event_loop())
```

### 5. Register router

```python
from app.api.routes import browser
api_router.include_router(browser.router)
```

### 6. `DATA_DIR` env var

Add `DATA_DIR: str = "/data"` to `Settings`. Profile `user_data_dir` =
`{DATA_DIR}/profiles/{account_id}`.

## Verification

```bash
cd backend
uv run pytest app/tests/ -x -q
# with running DB + KasmVNC/CloakBrowser available:
# POST /api/v1/accounts/{id}/launch → {"status": "running"}
# GET  /api/v1/accounts/{id}/status → {"status": "running"}
# POST /api/v1/accounts/{id}/stop  → {"status": "stopped"}
```

## Commit

```bash
git add -A
git commit -m "feat(browser): launch/stop/status routes, auto-launch on boot, orphan cleanup"
```
