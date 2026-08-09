"""Browser launch/stop/status routes."""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.api.deps import ApiKeyOrUser, SessionDep
from app.crud import get_account, get_accounts, get_site, upsert_profile
from app.models import (
    BrowserStatus,
    BrowserStatusResponse,
    CloakProfileUpdate,
    Message,
    RotationAccountStatus,
    RotationResponse,
)
from app.services.browser_manager import CloakProfileData, BrowserManager

router = APIRouter(tags=["browser"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _bm(request: Request):  # type: ignore[no-untyped-def]
    return request.app.state.browser_manager


def _profile_data(account) -> CloakProfileData:  # type: ignore[no-untyped-def]
    """Build CloakProfileData from account.profile, decrypting proxy."""
    p = account.profile
    site_url: str | None = account.site.url if account.site else None
    if p is None:
        return CloakProfileData(
            proxy=None,
            user_data_dir=None,
            user_agent=None,
            launch_args=[],
            start_url=site_url,
        )
    proxy: str | None = None
    if p.proxy:
        try:
            from app.core.encryption import decrypt

            proxy = decrypt(p.proxy)
        except Exception:
            proxy = p.proxy
    return CloakProfileData(
        proxy=proxy,
        user_data_dir=p.user_data_dir,
        user_agent=p.user_agent,
        launch_args=p.launch_args or [],
        fingerprint_seed=p.fingerprint_seed,
        platform=p.platform.value if p.platform else "windows",
        gpu_vendor=p.gpu_vendor,
        gpu_renderer=p.gpu_renderer,
        hardware_concurrency=p.hardware_concurrency,
        screen_width=p.screen_width or 1920,
        screen_height=p.screen_height or 768,
        locale=p.locale,
        timezone=p.timezone,
        humanize=p.humanize if p.humanize is not None else True,
        human_preset=p.human_preset.value if p.human_preset else "default",
        headless=p.headless if p.headless is not None else False,
        geoip=p.geoip if p.geoip is not None else True,
        clipboard_sync=p.clipboard_sync if p.clipboard_sync is not None else True,
        color_scheme=p.color_scheme.value if p.color_scheme else "light",
        start_url=site_url,
    )


def _status_response(account_id: uuid.UUID, bm: BrowserManager) -> BrowserStatusResponse:  # type: ignore[no-untyped-def]
    state = bm.get_state(account_id)
    if state is None:
        return BrowserStatusResponse(
            account_id=account_id, status=BrowserStatus.stopped
        )
    return BrowserStatusResponse(
        account_id=account_id,
        status=BrowserStatus(bm.get_status(account_id)),
        cdp_port=state.cdp_port,
        vnc_port=state.vnc_port,
        display=state.display,
        cdp_url=f"/api/v1/accounts/{account_id}/cdp/ws",
        cdp_http_url=f"/api/v1/accounts/{account_id}/cdp/json",
    )


# ---------------------------------------------------------------------------
# Per-account routes
# ---------------------------------------------------------------------------


@router.post(
    "/accounts/{account_id}/browser/launch", response_model=BrowserStatusResponse
)
async def launch_browser(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    bm = _bm(request)
    await bm.start(account_id, _profile_data(account))
    return _status_response(account_id, bm)


@router.delete("/accounts/{account_id}/browser", response_model=Message)
async def stop_browser(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    await _bm(request).stop(account_id)
    return Message(message="Browser stopped")


@router.get(
    "/accounts/{account_id}/browser/status", response_model=BrowserStatusResponse
)
def browser_status(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return _status_response(account_id, _bm(request))


# ---------------------------------------------------------------------------
# Rotate proxy
# ---------------------------------------------------------------------------


class RotateBody(BaseModel):
    proxy: str


@router.post("/accounts/{account_id}/browser/rotate", response_model=RotationResponse)
async def rotate_proxy(
    account_id: uuid.UUID,
    body: RotateBody,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    # Save new proxy (upsert_profile encrypts it)
    upsert_profile(
        session, account_id, CloakProfileUpdate(proxy=body.proxy), current_user.id
    )
    # Refresh account so profile has updated proxy
    session.refresh(account)

    bm = _bm(request)
    await bm.stop(account_id)
    await bm.start(account_id, _profile_data(account))

    state = bm.get_state(account_id)
    idle_timeout = account.site.idle_timeout_seconds if account.site else 300
    return RotationResponse(
        account_id=account_id,
        label=account.label,
        cdp_url=f"ws://localhost:{state.cdp_port}" if state else "",
        cdp_ws_url=f"ws://localhost:{state.cdp_port}" if state else "",
        cdp_http_url=f"http://localhost:{state.cdp_port}" if state else "",
        browser_status=BrowserStatus(bm.get_status(account_id)),
        idle_timeout_seconds=idle_timeout,
    )


# ---------------------------------------------------------------------------
# Site-wide bulk routes
# ---------------------------------------------------------------------------


@router.post(
    "/sites/{site_id}/browser/launch-all", response_model=list[RotationAccountStatus]
)
async def launch_all(
    site_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    accounts, _ = get_accounts(session, site_id, current_user.id)
    bm = _bm(request)

    async def _launch_one(account):  # type: ignore[no-untyped-def]
        try:
            await bm.start(account.id, _profile_data(account))
            return RotationAccountStatus(
                account_id=account.id,
                label=account.label,
                status=account.status,
                browser_status=BrowserStatus(bm.get_status(account.id)),
                cdp_url=(
                    f"ws://localhost:{bm.get_state(account.id).cdp_port}"
                    if bm.get_state(account.id)
                    else None
                ),
            )
        except Exception as exc:  # noqa: BLE001
            return RotationAccountStatus(
                account_id=account.id,
                label=account.label,
                status=account.status,
                browser_status=BrowserStatus.error,
                cdp_url=None,
            )

    results = await asyncio.gather(
        *[_launch_one(a) for a in accounts], return_exceptions=True
    )
    # return_exceptions=True means exceptions land as values; _launch_one already catches internally
    return [r for r in results if isinstance(r, RotationAccountStatus)]


@router.get("/accounts/{account_id}/screenshot")
async def screenshot(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    """Take screenshot via CDP Page.captureScreenshot. Returns PNG bytes."""
    import asyncio
    import base64
    import json

    import httpx
    import websockets
    from fastapi.responses import Response

    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    bm = _bm(request)
    state = bm.get_state(account_id)
    if not state:
        raise HTTPException(status_code=409, detail="Browser not running")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(f"http://localhost:{state.cdp_port}/json")
            targets = r.json()
        page_targets = [t for t in targets if t.get("type") == "page"]
        if not page_targets:
            raise HTTPException(status_code=409, detail="No page target")

        ws_url = page_targets[0]["webSocketDebuggerUrl"]
        async with websockets.connect(ws_url) as ws:
            await ws.send(
                json.dumps(
                    {
                        "id": 1,
                        "method": "Page.captureScreenshot",
                        "params": {"format": "png"},
                    }
                )
            )
            raw = await asyncio.wait_for(ws.recv(), timeout=10.0)
        data = json.loads(raw)
        png_b64 = data.get("result", {}).get("data")
        if not png_b64:
            raise HTTPException(status_code=500, detail="Screenshot failed")
        return Response(content=base64.b64decode(png_b64), media_type="image/png")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Screenshot error: {e}")


@router.delete("/sites/{site_id}/browser/stop-all", response_model=Message)
async def stop_all(
    site_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    accounts, _ = get_accounts(session, site_id, current_user.id)
    bm = _bm(request)
    await asyncio.gather(*[bm.stop(a.id) for a in accounts], return_exceptions=True)
    return Message(message=f"Stopped {len(accounts)} accounts")


@router.post("/accounts/{account_id}/vnc/start")
async def start_vnc(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    bm = _bm(request)
    if bm.get_status(account_id) != "running":
        raise HTTPException(status_code=409, detail="Browser not running")
    try:
        ws_port = await bm.start_vnc(account_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Browser not running")
    return {"vnc_port": ws_port}


@router.post("/accounts/{account_id}/vnc/keepalive")
async def keepalive_vnc(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    _bm(request).keepalive_vnc(account_id)
    return {"ok": True}


@router.delete("/accounts/{account_id}/vnc")
async def stop_vnc(
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    await _bm(request).stop_vnc(account_id)
    return {"ok": True}
