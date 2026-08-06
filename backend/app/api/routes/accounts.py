"""Accounts CRUD routes."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import ApiKeyOrUser, SessionDep
from app.crud import (
    bulk_update_account_status,
    create_account,
    delete_account,
    get_account,
    get_accounts,
    get_site,
    update_account,
)
from app.models import (
    AccountCreate,
    AccountPublic,
    AccountsPublic,
    AccountUpdate,
    BulkStatusUpdate,
    Message,
)

router = APIRouter(prefix="/sites/{site_id}/accounts", tags=["accounts"])


def _get_bm(request: Request):  # type: ignore[no-untyped-def]
    return request.app.state.browser_manager


@router.get("/", response_model=AccountsPublic)
def list_accounts(
    site_id: uuid.UUID, session: SessionDep, current_user: ApiKeyOrUser, request: Request
) -> Any:
    accounts, count = get_accounts(session, site_id, current_user.id)
    bm = _get_bm(request)
    data = [
        AccountPublic(**account.model_dump(), is_running=bm.get_status(account.id) == "running")
        for account in accounts
    ]
    return AccountsPublic(data=data, count=count)


@router.post("/", response_model=AccountPublic, status_code=201)
def create_account_route(
    site_id: uuid.UUID,
    session: SessionDep,
    current_user: ApiKeyOrUser,
    account_in: AccountCreate,
) -> Any:
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    return create_account(session, account_in, site_id, current_user.id)


@router.get("/{account_id}", response_model=AccountPublic)
def get_account_route(
    site_id: uuid.UUID,
    account_id: uuid.UUID,
    session: SessionDep,
    current_user: ApiKeyOrUser,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account or account.site_id != site_id:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.patch("/{account_id}", response_model=AccountPublic)
def update_account_route(
    site_id: uuid.UUID,
    account_id: uuid.UUID,
    session: SessionDep,
    current_user: ApiKeyOrUser,
    account_in: AccountUpdate,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account or account.site_id != site_id:
        raise HTTPException(status_code=404, detail="Account not found")
    return update_account(session, account, account_in)


@router.delete("/{account_id}", response_model=Message)
async def delete_account_route(
    site_id: uuid.UUID,
    account_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: ApiKeyOrUser,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account or account.site_id != site_id:
        raise HTTPException(status_code=404, detail="Account not found")
    await _get_bm(request).stop(account_id)
    delete_account(session, account)
    return Message(message="Account deleted")


@router.post("/bulk-status", response_model=Message)
def bulk_status_route(
    site_id: uuid.UUID,
    session: SessionDep,
    current_user: ApiKeyOrUser,
    body: BulkStatusUpdate,
) -> Any:
    updated = bulk_update_account_status(session, body.account_ids, body.status, current_user.id)
    return Message(message=f"Updated {updated} accounts")
