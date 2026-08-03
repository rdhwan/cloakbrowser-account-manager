# Plan 05 — VNC, CDP & Clipboard

## Goal

VNC WebSocket proxy (RFB), CDP WebSocket passthrough, clipboard read/write
routes. All wired to running `BrowserManager` state.

> **Note:** VNC is the primary interface for manual login flows (not just
> automation viewing). Users open the VNC viewer, interact with the browser
> manually to log in, complete 2FA, etc. The RFB proxy must be solid for
> interactive use, not just read-only streaming.

## Scope

Backend only.

## Steps

### 1. `api/routes/vnc.py` — VNC WebSocket proxy

```python
router = APIRouter(tags=["vnc"])

@router.websocket("/accounts/{id}/vnc")
async def vnc_proxy(
    id: UUID,
    websocket: WebSocket,
    token: str | None = Query(default=None),
    session: SessionDep = ...,
    bm: BrowserManagerDep = ...,
):
```

Auth: accept `?token=` JWT or cookie. Reject if unauthenticated → close 4401.

RFB proxy logic (port from `examples/`):
- Connect to `127.0.0.1:{state.vnc_port}` (KasmVNC WS)
- CSWSH origin check — reject non-local origins
- Encoding whitelist: raw, copyrect, zlib, tight, zrle only
- **PointerEvent rewrite**: 6-byte → 11-byte KasmVNC format
- **KasmVNC BinaryClipboard** (type 180) → standard ServerCutText (type 3)
- **Strip** unsupported extension types: 150, 248, 252, 255
- Two paired coroutines: `client→vnc` + `vnc→client`
- Mutual cancellation on disconnect — either side disconnects kills sibling
- `asyncio.wait_for()` on all reads — never block indefinitely
- Guard: `ConnectionResetError`, `asyncio.IncompleteReadError` — log + close, don't crash server

```python
async def _pipe(src, dst, transform=None):
    try:
        while True:
            data = await asyncio.wait_for(src.receive_bytes(), timeout=30.0)
            if transform:
                data = transform(data)
            await dst.send_bytes(data)
    except (WebSocketDisconnect, ConnectionResetError, asyncio.TimeoutError):
        pass
    finally:
        # cancel sibling task — set via task group
```

### 2. `api/routes/cdp.py` — CDP proxy routes

```python
router = APIRouter(tags=["cdp"])

# Info endpoint
@router.get("/accounts/{id}/cdp", response_model=CdpInfoResponse)
def get_cdp_info(id: UUID, ...) -> Any:
    # returns CdpInfoResponse with ws URL, http URL, usage hint

# JSON passthrough
@router.get("/accounts/{id}/cdp/json/version")
async def cdp_json_version(id: UUID, ...) -> Any:
    # httpx GET to http://127.0.0.1:{cdp_port}/json/version
    # rewrite wsDebuggerUrl → /api/v1/accounts/{id}/cdp

@router.get("/accounts/{id}/cdp/json/list")
async def cdp_json_list(id: UUID, ...) -> Any:
    # httpx GET, rewrite ws URLs

# Browser-level CDP WebSocket
@router.websocket("/accounts/{id}/cdp")
async def cdp_ws_browser(id: UUID, websocket: WebSocket, ...) -> None:
    # connect to ws://127.0.0.1:{cdp_port}/json/version → get browser WS URL
    # pipe bidirectionally — same pattern as VNC proxy

# Page-level CDP WebSocket
@router.websocket("/accounts/{id}/cdp/devtools/{path:path}")
async def cdp_ws_page(id: UUID, path: str, websocket: WebSocket, ...) -> None:
    # connect to ws://127.0.0.1:{cdp_port}/devtools/{path}
    # pipe bidirectionally
```

Add to `models.py`:
```python
class CdpInfoResponse(SQLModel):
    account_id: uuid.UUID
    cdp_url: str         # ws://host/api/v1/accounts/{id}/cdp
    cdp_http_url: str    # http://host/api/v1/accounts/{id}/cdp/json
    browser_status: BrowserStatus
    usage_hint: str = "Use with Playwright: connect_over_cdp(cdp_url)"
```

Both CDP WS handlers: same paired-coroutine + mutual-cancellation pattern as VNC.

`httpx.AsyncClient` used with `async with` — no module-level singleton.

### 3. `api/routes/clipboard.py`

```python
router = APIRouter(tags=["clipboard"])

@router.get("/accounts/{id}/clipboard", response_model=ClipboardResponse)
async def read_clipboard(id: UUID, ...) -> Any:
    # 1. Try CDP: page.evaluate("window.__clipboardText") via Playwright
    # 2. Fallback: clipboard_service.read_clipboard(state.display)
    # Max 1 MB guard: truncate if over

@router.post("/accounts/{id}/clipboard")
async def write_clipboard(id: UUID, body: ClipboardRequest, ...) -> Any:
    # clipboard_service.write_clipboard(state.display, body.text)
    # 1 MB guard on body.text
```

Add to `models.py`:
```python
class ClipboardRequest(SQLModel):
    text: str = Field(max_length=1_000_000)

class ClipboardResponse(SQLModel):
    text: str
    source: str  # "cdp" or "xclip"
```

CDP clipboard read: `asyncio.wait_for(page.evaluate(...), timeout=2.0)` — never let hung CDP call block.

### 4. Register routers

```python
from app.api.routes import vnc, cdp, clipboard
api_router.include_router(vnc.router)
api_router.include_router(cdp.router)
api_router.include_router(clipboard.router)
```

### 5. Auth for WebSocket routes

Create helper `get_ws_user(token, cookie, session)` in `api/deps.py`:
```python
async def get_ws_user(
    websocket: WebSocket,
    session: AsyncSession,
    token: str | None = Query(default=None),
) -> User:
    # check ?token= first, then cookie "access_token"
    # raise WebSocketException(code=4401) if invalid
```

### 6. `httpx` dependency

Add to `backend/pyproject.toml` if not present:
```toml
"httpx>=0.27.0,<1.0.0",
```

## Verification

```bash
cd backend
uv run pytest app/tests/ -x -q
# with running browser:
# wscat -c "ws://localhost:8000/api/v1/accounts/{id}/vnc?token=..."  → RFB handshake
# curl http://localhost:8000/api/v1/accounts/{id}/cdp/json/version  → JSON with rewritten URLs
```

## Commit

```bash
git add -A
git commit -m "feat(realtime): VNC RFB proxy, CDP passthrough, clipboard routes"
```
