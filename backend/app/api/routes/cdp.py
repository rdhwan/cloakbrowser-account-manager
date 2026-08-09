"""CDP proxy routes — plan 05."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

import httpx
import websockets
from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from sqlmodel import SQLModel

from app.api.deps import ApiKeyOrUser, BrowserManagerDep, SessionDep
from app.crud import get_account

from app.api.deps import get_ws_user
from app.core.db import engine
from sqlmodel import Session

router = APIRouter(tags=["cdp"])
logger = logging.getLogger("cloakbrowser.cdp")


def _raw_token(request: Request) -> str:
    """Extract raw bearer token from Authorization header."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return ""


class CdpInfoResponse(SQLModel):
    account_id: uuid.UUID
    cdp_url: str | None = None       # HTTP base for connect_over_cdp: .../cdp/json
    cdp_ws_url: str | None = None    # Full ws:// URL with ?token= for direct WS connect
    browser_status: str = "stopped"
    usage_hint: str = (
        "Pass cdp_url to connect_over_cdp(). "
        "Pass cdp_ws_url to connect() for page-level CDP. "
        "Both require Authorization header or ?token= query param."
    )


@router.get("/accounts/{account_id}/cdp", response_model=CdpInfoResponse)
def get_cdp_info(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
    bm: BrowserManagerDep,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(404, "Account not found")
    state = bm.get_state(account_id)
    if not state:
        return CdpInfoResponse(account_id=account_id, browser_status="stopped")
    token = _raw_token(request)
    base = str(request.base_url).rstrip("/")
    return CdpInfoResponse(
        account_id=account_id,
        cdp_url=f"{base}/api/v1/accounts/{account_id}/cdp/json",
        cdp_ws_url=f"{base.replace('http://', 'ws://').replace('https://', 'wss://')}/api/v1/accounts/{account_id}/cdp/ws?token={token}",
        browser_status=bm.get_status(account_id),
    )


@router.get("/accounts/{account_id}/cdp/json/version")
async def cdp_json_version(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
    bm: BrowserManagerDep,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(404, "Account not found")
    state = bm.get_state(account_id)
    if not state:
        raise HTTPException(409, "Browser not running")
    async with httpx.AsyncClient() as client:
        r = await client.get(f"http://localhost:{state.cdp_port}/json/version")
    data = r.json()
    if "webSocketDebuggerUrl" in data:
        token = _raw_token(request)
        base_ws = str(request.base_url).rstrip("/").replace("http://", "ws://").replace("https://", "wss://")
        data["webSocketDebuggerUrl"] = f"{base_ws}/api/v1/accounts/{account_id}/cdp/ws?token={token}"
    return data


@router.get("/accounts/{account_id}/cdp/json")
async def cdp_json_list(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
    bm: BrowserManagerDep,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(404, "Account not found")
    state = bm.get_state(account_id)
    if not state:
        raise HTTPException(409, "Browser not running")
    async with httpx.AsyncClient() as client:
        r = await client.get(f"http://localhost:{state.cdp_port}/json")
    data = r.json()
    token = _raw_token(request)
    base_ws = str(request.base_url).rstrip("/").replace("http://", "ws://").replace("https://", "wss://")
    for target in data:
        ws = target.get("webSocketDebuggerUrl", "")
        if ws:
            page_id = ws.rstrip("/").split("/")[-1]
            target["webSocketDebuggerUrl"] = (
                f"{base_ws}/api/v1/accounts/{account_id}/cdp/page/{page_id}?token={token}"
            )
    return data


async def _cdp_pipe(client_ws: WebSocket, backend_ws, reset_fn=None) -> None:  # type: ignore[no-untyped-def]
    """Bidirectional proxy between FastAPI WebSocket and websockets connection."""
    c2b_count = 0
    b2c_count = 0
    _last_reset: float = 0.0  # ponytail: shared debounce state; closures mutate via list trick below
    _last_reset_box = [0.0]  # mutable container so both inner funcs share one clock

    def _maybe_reset() -> None:
        if reset_fn and time.monotonic() - _last_reset_box[0] >= 5.0:
            reset_fn()
            _last_reset_box[0] = time.monotonic()

    async def client_to_backend() -> None:
        nonlocal c2b_count
        try:
            while True:
                msg = await client_ws.receive()
                if "bytes" in msg and msg["bytes"] is not None:
                    await backend_ws.send(msg["bytes"])
                    c2b_count += 1
                    _maybe_reset()
                elif "text" in msg and msg["text"] is not None:
                    logger.debug("CDP c→b msg #%d: %.200s", c2b_count + 1, msg["text"])
                    await backend_ws.send(msg["text"])
                    c2b_count += 1
                    _maybe_reset()
        except (WebSocketDisconnect, ConnectionResetError):
            logger.debug("CDP c→b disconnected after %d msgs", c2b_count)
        except Exception as exc:
            logger.warning("CDP c→b closed after %d msgs: %s", c2b_count, exc)

    async def backend_to_client() -> None:
        nonlocal b2c_count
        try:
            async for message in backend_ws:
                if isinstance(message, bytes):
                    await client_ws.send_bytes(message)
                else:
                    logger.debug("CDP b→c msg #%d: %.200s", b2c_count + 1, message)
                    await client_ws.send_text(message)
                b2c_count += 1
                _maybe_reset()
        except (WebSocketDisconnect, ConnectionResetError):
            logger.debug("CDP b→c disconnected after %d msgs", b2c_count)
        except Exception as exc:
            logger.warning("CDP b→c closed after %d msgs: %s", b2c_count, exc)

    c2b = asyncio.create_task(client_to_backend(), name="cdp-c2b")  # Fix 4: named task, exceptions surface
    b2c = asyncio.create_task(backend_to_client(), name="cdp-b2c")
    _done, pending = await asyncio.wait([c2b, b2c], return_when=asyncio.FIRST_COMPLETED)
    for t in pending:
        t.cancel()
    logger.info("CDP pipe done — c→b: %d msgs, b→c: %d msgs", c2b_count, b2c_count)


@router.websocket("/accounts/{account_id}/cdp/ws")
async def cdp_ws_browser(
    account_id: uuid.UUID,
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Proxy to browser-level DevTools WebSocket."""
    logger.info(
        "CDP WS connect attempt account=%s token_present=%s headers=%s",
        account_id,
        bool(token),
        dict(websocket.headers),
    )

    with Session(engine) as session:
        try:
            user = await get_ws_user(websocket, session, token)
        except Exception as exc:
            logger.warning("CDP WS auth failed account=%s: %s", account_id, exc)
            await websocket.close(code=4401)
            return

    logger.info("CDP WS auth ok account=%s user=%s", account_id, user.id)

    bm = websocket.app.state.browser_manager
    account = None
    with Session(engine) as session:
        account = get_account(session, account_id, user.id)
    if not account:
        logger.warning("CDP WS account not found account=%s user=%s", account_id, user.id)
        await websocket.close(code=4404)
        return

    state = bm.get_state(account_id)
    if not state:
        logger.warning("CDP WS browser not running account=%s", account_id)
        await websocket.close(code=4409)
        return

    logger.info(
        "CDP WS browser running account=%s cdp_port=%d pid=%d",
        account_id, state.cdp_port, state.pid,
    )

    await websocket.accept()
    try:
        # /json/version gives us the browser-level wsDebuggerUrl
        async with httpx.AsyncClient() as client:
            r = await client.get(f"http://localhost:{state.cdp_port}/json/version")
        version_data = r.json()
        logger.info(
            "CDP WS /json/version account=%s status=%d body=%s",
            account_id, r.status_code, version_data,
        )
        ws_url = version_data.get(
            "webSocketDebuggerUrl", f"ws://localhost:{state.cdp_port}/json/version"
        )
        logger.info("CDP WS connecting backend account=%s ws_url=%s", account_id, ws_url)
        async with websockets.connect(
            ws_url,
            max_size=None,        # CDP messages can be many MB (page.content(), DOM snapshots)
            ping_interval=None,   # DevTools backend has no WS ping/pong
            ping_timeout=None,
        ) as backend_ws:
            logger.info("CDP WS backend connected account=%s — piping", account_id)
            bm.reset_idle_timer(account_id)
            await _cdp_pipe(
                websocket, backend_ws, reset_fn=lambda: bm.reset_idle_timer(account_id)
            )
        logger.info("CDP WS pipe closed cleanly account=%s", account_id)
    except Exception as exc:
        logger.warning("CDP WS proxy error account=%s: %s", account_id, exc, exc_info=True)
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
        bm.reset_idle_timer(account_id)


@router.websocket("/accounts/{account_id}/cdp/page/{page_id}")
async def cdp_ws_page(
    account_id: uuid.UUID,
    page_id: str,
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Proxy to page-level DevTools WebSocket."""
    logger.info(
        "CDP page connect attempt account=%s page=%s token_present=%s",
        account_id, page_id, bool(token),
    )

    with Session(engine) as session:
        try:
            user = await get_ws_user(websocket, session, token)
        except Exception as exc:
            logger.warning("CDP page auth failed account=%s page=%s: %s", account_id, page_id, exc)
            await websocket.close(code=4401)
            return

    logger.info("CDP page auth ok account=%s page=%s user=%s", account_id, page_id, user.id)

    bm = websocket.app.state.browser_manager
    with Session(engine) as session:
        account = get_account(session, account_id, user.id)
    if not account:
        logger.warning("CDP page account not found account=%s", account_id)
        await websocket.close(code=4404)
        return

    state = bm.get_state(account_id)
    if not state:
        logger.warning("CDP page browser not running account=%s", account_id)
        await websocket.close(code=4409)
        return

    await websocket.accept()
    try:
        ws_url = f"ws://localhost:{state.cdp_port}/devtools/page/{page_id}"
        logger.info("CDP page connecting backend account=%s ws_url=%s", account_id, ws_url)
        async with websockets.connect(
            ws_url,
            max_size=None,        # CDP messages can be many MB (page.content(), DOM snapshots)
            ping_interval=None,   # DevTools backend has no WS ping/pong
            ping_timeout=None,
        ) as backend_ws:
            logger.info("CDP page backend connected account=%s page=%s — piping", account_id, page_id)
            bm.reset_idle_timer(account_id)
            await _cdp_pipe(
                websocket, backend_ws, reset_fn=lambda: bm.reset_idle_timer(account_id)
            )
        logger.info("CDP page pipe closed cleanly account=%s page=%s", account_id, page_id)
    except Exception as exc:
        logger.warning(
            "CDP page proxy error account=%s page=%s: %s", account_id, page_id, exc, exc_info=True
        )
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
        bm.reset_idle_timer(account_id)
