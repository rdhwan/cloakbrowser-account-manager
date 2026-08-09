"""CDP session lock routes."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlmodel import SQLModel

from app.api.deps import ApiKeyOrUser
from app.services.cdp_lock import (
    DEFAULT_LOCK_TTL,
    acquire_lock,
    heartbeat_lock,
    lock_status,
    release_lock,
)

router = APIRouter(tags=["lock"])


# --- request/response models ---

class LockAcquireRequest(SQLModel):
    lock_id: str | None = None
    ttl_seconds: int = DEFAULT_LOCK_TTL


class LockAcquiredResponse(SQLModel):
    lock_id: str
    expires_at: datetime


class LockReleaseRequest(SQLModel):
    lock_id: str


class LockReleasedResponse(SQLModel):
    released: bool


class LockHeartbeatRequest(SQLModel):
    lock_id: str
    ttl_seconds: int = DEFAULT_LOCK_TTL


class LockRenewedResponse(SQLModel):
    renewed: bool


class LockStatusResponse(SQLModel):
    locked: bool
    expires_at: datetime | None


# --- endpoints ---

@router.post("/accounts/{account_id}/lock/acquire", response_model=LockAcquiredResponse)
async def acquire_account_lock(
    account_id: uuid.UUID,
    body: LockAcquireRequest,
    current_user: ApiKeyOrUser,
) -> Any:
    acquired = await acquire_lock(
        account_id,
        lock_id=body.lock_id,
        ttl_seconds=body.ttl_seconds,
    )
    if acquired is None:
        _, expires_at = await lock_status(account_id)
        raise HTTPException(
            status_code=409,
            detail={"detail": "locked", "expires_at": expires_at.isoformat() if expires_at else None},
        )
    return LockAcquiredResponse(lock_id=acquired.lock_id, expires_at=acquired.expires_at)


@router.post("/accounts/{account_id}/lock/release", response_model=LockReleasedResponse)
async def release_account_lock(
    account_id: uuid.UUID,
    body: LockReleaseRequest,
    current_user: ApiKeyOrUser,
) -> Any:
    result = await release_lock(account_id, body.lock_id)
    if result == "not_found":
        raise HTTPException(404, "no lock held for this account")
    if result == "forbidden":
        raise HTTPException(403, "lock held by a different caller — your lock likely expired")
    return LockReleasedResponse(released=True)


@router.post("/accounts/{account_id}/lock/heartbeat", response_model=LockRenewedResponse)
async def heartbeat_account_lock(
    account_id: uuid.UUID,
    body: LockHeartbeatRequest,
    current_user: ApiKeyOrUser,
) -> Any:
    result = await heartbeat_lock(account_id, body.lock_id, ttl_seconds=body.ttl_seconds)
    if result == "not_found":
        raise HTTPException(404, "no lock held for this account")
    if result == "forbidden":
        raise HTTPException(403, "lock held by a different caller — your lock likely expired")
    return LockRenewedResponse(renewed=True)


@router.get("/accounts/{account_id}/lock/status", response_model=LockStatusResponse)
async def get_account_lock_status(
    account_id: uuid.UUID,
    current_user: ApiKeyOrUser,
) -> Any:
    locked, expires_at = await lock_status(account_id)
    return LockStatusResponse(locked=locked, expires_at=expires_at)
