"""Site-level account rotation routes."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, HTTPException, Request
from sqlmodel import SQLModel

from app.api.routes.cdp import _raw_token

from app.api.deps import ApiKeyOrUser, CurrentUser, SessionDep
from app.crud import get_accounts, get_site
from app.models import (
    BrowserStatus,
    Message,
    RotationAccountStatus,
    RotationResponse,
    SitePublic,
)
from app.services.rotation import get_next_account_id

router = APIRouter(tags=["rotation"])


def _bm(request: Request):  # type: ignore[no-untyped-def]
    return request.app.state.browser_manager


@router.get("/sites/{site_id}/rotate", response_model=RotationResponse)
async def rotate(
    site_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    """Return next account in rotation. Starts browser if not running."""
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    if not site.rotation_enabled:
        raise HTTPException(status_code=400, detail="Rotation not enabled for this site")

    accounts, _ = get_accounts(session, site_id, current_user.id)
    active = [a for a in accounts if a.status.value == "active"]
    if not active:
        raise HTTPException(status_code=404, detail="No active accounts")

    bm = _bm(request)

    # max_concurrency check
    running_count = sum(1 for a in active if bm.get_status(a.id) == "running")
    if running_count >= site.max_concurrency:
        raise HTTPException(status_code=429, detail=f"Max concurrency {site.max_concurrency} reached")

    account_ids = [a.id for a in active]
    account_id = get_next_account_id(site_id, account_ids)
    if account_id is None:
        raise HTTPException(status_code=404, detail="No account available for rotation")
    account = next(a for a in active if a.id == account_id)

    status = bm.get_status(account_id)
    if status != "running":
        from app.api.routes.browser import _profile_data
        await bm.start(account_id, _profile_data(account))

    # ponytail: idle timer disabled — CDP scraper sessions bypass proxy so timer never resets.
    # Re-enable when scraper calls /vnc/keepalive or routes CDP through CBAM proxy.
    # if site.idle_timeout_seconds != 0:
    #     bm.set_idle_timer(account_id, site.idle_timeout_seconds)

    state = bm.get_state(account_id)
    idle_resets_at = (
        datetime.now(timezone.utc) + timedelta(seconds=site.idle_timeout_seconds)
        if site.idle_timeout_seconds > 0 else None
    )
    token = _raw_token(request)
    base = str(request.base_url).rstrip("/")
    base_ws = base.replace("http://", "ws://").replace("https://", "wss://")
    return RotationResponse(
        account_id=account_id,
        label=account.label,
        # HTTP base for Playwright connect_over_cdp() — probe /json/version from this
        cdp_url=f"{base}/api/v1/accounts/{account_id}/cdp/json" if state else "",
        # Full ws:// URL with auth token for direct WebSocket connect
        cdp_ws_url=f"{base_ws}/api/v1/accounts/{account_id}/cdp/ws?token={token}" if state else "",
        browser_status=BrowserStatus(bm.get_status(account_id)),
        idle_timeout_seconds=site.idle_timeout_seconds,
        idle_resets_at=idle_resets_at,
    )


@router.get("/sites/{site_id}/rotation/accounts", response_model=list[RotationAccountStatus])
def rotation_accounts(
    site_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    """List all accounts with their current browser status."""
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    accounts, _ = get_accounts(session, site_id, current_user.id)
    bm = _bm(request)
    return [
        RotationAccountStatus(
            account_id=a.id,
            label=a.label,
            status=a.status,
            browser_status=BrowserStatus(bm.get_status(a.id)),
            cdp_url=f"/api/v1/accounts/{a.id}/cdp/ws" if bm.get_state(a.id) else None,
        )
        for a in accounts
    ]


class RotationConfig(SQLModel):
    rotation_enabled: bool | None = None
    max_concurrency: int | None = None
    idle_timeout_seconds: int | None = None


@router.patch("/sites/{site_id}/rotation/config", response_model=SitePublic)
def update_rotation_config(
    site_id: uuid.UUID,
    body: RotationConfig,
    session: SessionDep,
    current_user: CurrentUser,
):
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    data = body.model_dump(exclude_unset=True)
    site.sqlmodel_update(data)
    session.add(site)
    session.commit()
    session.refresh(site)
    return site

