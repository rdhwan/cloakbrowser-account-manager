"""CDP proxy routes — plan 05."""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

import httpx
import websockets
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlmodel import SQLModel

from app.api.deps import BrowserManagerDep, CurrentUser, SessionDep
from app.crud import get_account

router = APIRouter(tags=["cdp"])
logger = logging.getLogger("cloakbrowser.cdp")


class CdpInfoResponse(SQLModel):
    account_id: uuid.UUID
    cdp_url: str | None = None
    cdp_http_url: str | None = None
    browser_status: str = "stopped"
    usage_hint: str = "Use CDP over HTTP; WebSocket passthrough not available"


@router.get("/accounts/{account_id}/cdp", response_model=CdpInfoResponse)
def get_cdp_info(
    account_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    bm: BrowserManagerDep,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(404, "Account not found")
    state = bm.get_state(account_id)
    if not state:
        return CdpInfoResponse(account_id=account_id, browser_status="stopped")
    return CdpInfoResponse(
        account_id=account_id,
        cdp_url=f"ws://localhost:{state.cdp_port}",
        cdp_http_url=f"http://localhost:{state.cdp_port}",
        browser_status=bm.get_status(account_id),
    )


@router.get("/accounts/{account_id}/cdp/json/version")
async def cdp_json_version(
    account_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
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
    return r.json()


@router.get("/accounts/{account_id}/cdp/json")
async def cdp_json_list(
    account_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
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
    return r.json()


async def _cdp_pipe(client_ws: WebSocket, backend_ws) -> None:  # type: ignore[no-untyped-def]
    """Bidirectional proxy between FastAPI WebSocket and websockets connection."""
    async def client_to_backend() -> None:
        try:
            while True:
                data = await client_ws.receive_bytes()
                await backend_ws.send(data)
        except (WebSocketDisconnect, ConnectionResetError):
            pass
        except Exception as exc:
            logger.debug("CDP c→b closed: %s", exc)

    async def backend_to_client() -> None:
        try:
            async for message in backend_ws:
                if isinstance(message, bytes):
                    await client_ws.send_bytes(message)
                else:
                    await client_ws.send_text(message)
        except (WebSocketDisconnect, ConnectionResetError):
            pass
        except Exception as exc:
            logger.debug("CDP b→c closed: %s", exc)

    c2b = asyncio.ensure_future(client_to_backend())
    b2c = asyncio.ensure_future(backend_to_client())
    _done, pending = await asyncio.wait([c2b, b2c], return_when=asyncio.FIRST_COMPLETED)
    for t in pending:
        t.cancel()


@router.websocket("/accounts/{account_id}/cdp/ws")
async def cdp_ws_browser(
    account_id: uuid.UUID,
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Proxy to browser-level DevTools WebSocket."""
    from app.api.deps import get_ws_user, get_db
    from app.core.db import engine
    from sqlmodel import Session

    with Session(engine) as session:
        try:
            user = await get_ws_user(websocket, session, token)
        except Exception:
            await websocket.close(code=4401)
            return

    bm = websocket.app.state.browser_manager
    account = None
    with Session(engine) as session:
        account = get_account(session, account_id, user.id)
    if not account:
        await websocket.close(code=4404)
        return

    state = bm.get_state(account_id)
    if not state:
        await websocket.close(code=4409)
        return

    await websocket.accept()
    try:
        # /json/version gives us the browser-level wsDebuggerUrl
        async with httpx.AsyncClient() as client:
            r = await client.get(f"http://localhost:{state.cdp_port}/json/version")
        ws_url = r.json().get("webSocketDebuggerUrl", f"ws://localhost:{state.cdp_port}/json/version")
        async with websockets.connect(ws_url) as backend_ws:
            await _cdp_pipe(websocket, backend_ws)
    except Exception as exc:
        logger.warning("CDP ws proxy error account=%s: %s", account_id, exc)
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


@router.websocket("/accounts/{account_id}/cdp/page/{page_id}")
async def cdp_ws_page(
    account_id: uuid.UUID,
    page_id: str,
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Proxy to page-level DevTools WebSocket."""
    from app.api.deps import get_ws_user
    from app.core.db import engine
    from sqlmodel import Session

    with Session(engine) as session:
        try:
            user = await get_ws_user(websocket, session, token)
        except Exception:
            await websocket.close(code=4401)
            return

    bm = websocket.app.state.browser_manager
    with Session(engine) as session:
        account = get_account(session, account_id, user.id)
    if not account:
        await websocket.close(code=4404)
        return

    state = bm.get_state(account_id)
    if not state:
        await websocket.close(code=4409)
        return

    await websocket.accept()
    try:
        ws_url = f"ws://localhost:{state.cdp_port}/{page_id}"
        async with websockets.connect(ws_url) as backend_ws:
            await _cdp_pipe(websocket, backend_ws)
    except Exception as exc:
        logger.warning("CDP page proxy error account=%s page=%s: %s", account_id, page_id, exc)
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
