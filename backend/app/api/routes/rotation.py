"""Site-level account rotation routes."""
from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, HTTPException, Query, Request
from sqlmodel import SQLModel

from app.api.routes.cdp import _raw_token

from app.api.deps import ApiKeyOrUser, CurrentUser, SessionDep
from app.crud import get_accounts, get_site
from app.models import (
    BrowserStatus,
    Message,
    RotationAccountStatus,
    RotationAvailability,
    RotationResponse,
    SitePublic,
)
from app.services.cdp_lock import acquire_lock, lock_status
from app.services.rotation import get_next_account_id

router = APIRouter(tags=["rotation"])

# Hard cap for blocking rotate's wait_seconds, enforced via Query(le=...)
MAX_WAIT_SECONDS = 30
# How long to back off between ring sweeps when the whole pool is locked
WAIT_POLL_INTERVAL_SECONDS = 0.5


def _bm(request: Request):  # type: ignore[no-untyped-def]
    return request.app.state.browser_manager


def _rotation_response(
    request: Request, site, account, bm, lock_result
) -> RotationResponse:
    state = bm.get_state(account.id)
    idle_resets_at = (
        datetime.now(timezone.utc) + timedelta(seconds=site.idle_timeout_seconds)
        if site.idle_timeout_seconds > 0 else None
    )
    token = _raw_token(request)
    base = str(request.base_url).rstrip("/")
    base_ws = base.replace("http://", "ws://").replace("https://", "wss://")
    return RotationResponse(
        account_id=account.id,
        label=account.label,
        # HTTP base for Playwright connect_over_cdp() — probe /json/version from this
        cdp_url=f"{base}/api/v1/accounts/{account.id}/cdp/json" if state else "",
        cdp_http_url=f"{base}/api/v1/accounts/{account.id}/cdp/json" if state else "",
        # Full ws:// URL with auth token for direct WebSocket connect
        cdp_ws_url=f"{base_ws}/api/v1/accounts/{account.id}/cdp/ws?token={token}" if state else "",
        browser_status=BrowserStatus(bm.get_status(account.id)),
        idle_timeout_seconds=site.idle_timeout_seconds,
        idle_resets_at=idle_resets_at,
        lock_id=lock_result.lock_id,
        lock_expires_at=lock_result.expires_at,
    )


async def _rotate_once(request: Request, session: SessionDep, site, current_user) -> RotationResponse:
    """Single round-robin attempt. Raises 404/400/429/409 on failure."""
    accounts, _ = get_accounts(session, site.id, current_user.id)
    active = [a for a in accounts if a.status.value == "active"]
    if not active:
        raise HTTPException(status_code=404, detail="No active accounts")

    bm = _bm(request)

    # max_concurrency check
    running_count = sum(1 for a in active if bm.get_status(a.id) == "running")
    if running_count >= site.max_concurrency:
        raise HTTPException(
            status_code=429,
            detail=f"Max concurrency {site.max_concurrency} reached",
            headers={"Retry-After": "3"},
        )

    account_ids = [a.id for a in active]
    account_id = get_next_account_id(site.id, account_ids)
    if account_id is None:
        raise HTTPException(status_code=404, detail="No account available for rotation")
    account = next(a for a in active if a.id == account_id)

    status = bm.get_status(account_id)
    if status != "running":
        from app.api.routes.browser import _profile_data
        try:
            await bm.start(account_id, _profile_data(account))
        except RuntimeError as exc:
            # bm.start() raises bare RuntimeError for transient capacity states:
            # "start already in progress" (concurrent rotate on same cold account)
            # and "no free CDP/display slots". These are semantically "account
            # busy" — map to 409 so callers retry (and wait_seconds absorbs them
            # server-side) instead of surfacing an unhandled 500 on the hot path.
            raise HTTPException(
                status_code=409,
                detail=f"Browser unavailable for account: {exc}",
            )

    lock_result = await acquire_lock(account_id)
    if lock_result is None:
        raise HTTPException(
            status_code=409,
            detail="Account CDP session already locked by another caller",
        )

    # ponytail: idle timer disabled — CDP scraper sessions bypass proxy so timer never resets.
    # Re-enable when scraper calls /vnc/keepalive or routes CDP through CBAM proxy.
    # if site.idle_timeout_seconds != 0:
    #     bm.set_idle_timer(account_id, site.idle_timeout_seconds)

    return _rotation_response(request, site, account, bm, lock_result)


@router.get("/sites/{site_id}/rotate", response_model=RotationResponse)
async def rotate(
    site_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
    wait_seconds: int = Query(default=0, ge=0, le=MAX_WAIT_SECONDS),
):
    """Return next account in rotation. Starts browser if not running.

    With wait_seconds=0 (default), returns immediately: 200 with a lock, or
    409 if the picked account is locked. With wait_seconds>0, retries the
    round-robin ring until a lock is acquired or the deadline passes (409).
    """
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    if not site.rotation_enabled:
        raise HTTPException(status_code=400, detail="Rotation not enabled for this site")

    if wait_seconds == 0:
        return await _rotate_once(request, session, site, current_user)

    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            return await _rotate_once(request, session, site, current_user)
        except HTTPException as exc:
            # Only lock-contention (409) is worth retrying. 404/400/429 are
            # configuration or hard-capacity states — surface them immediately.
            if exc.status_code != 409:
                raise
            if time.monotonic() >= deadline:
                raise HTTPException(
                    status_code=409,
                    detail=f"No account became available within {wait_seconds}s",
                )
            await asyncio.sleep(WAIT_POLL_INTERVAL_SECONDS)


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


@router.get(
    "/sites/{site_id}/rotation/available",
    response_model=RotationAvailability,
)
async def rotation_availability(
    site_id: uuid.UUID,
    session: SessionDep,
    current_user: ApiKeyOrUser,
):
    """Return lock-availability counts for the site's active accounts.

    Monitoring/alerting only — not atomic, so do not use for dispatch gating;
    rotate() remains the only atomic check.
    """
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    accounts, _ = get_accounts(session, site_id, current_user.id)
    active = [a for a in accounts if a.status.value == "active"]

    # Fan out lock_status concurrently; each call is a 2-command Redis pipeline
    statuses = await asyncio.gather(*(lock_status(a.id) for a in active))
    locked = sum(1 for is_locked, _ in statuses if is_locked)

    total = len(active)
    return RotationAvailability(total=total, locked=locked, available=total - locked)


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

