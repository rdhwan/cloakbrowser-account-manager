"""Clipboard routes — plan 05."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlmodel import SQLModel

from app.api.deps import BrowserManagerDep, CurrentUser, SessionDep
from app.crud import get_account
from app.services.clipboard_service import read_clipboard, write_clipboard

router = APIRouter(tags=["clipboard"])


class ClipboardPayload(SQLModel):
    text: str


@router.get("/accounts/{account_id}/clipboard", response_model=ClipboardPayload)
async def get_clipboard(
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
    text = await read_clipboard(state.display)
    return ClipboardPayload(text=text)


@router.post("/accounts/{account_id}/clipboard", response_model=ClipboardPayload)
async def set_clipboard(
    account_id: uuid.UUID,
    body: ClipboardPayload,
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
    if len(body.text) > 1_000_000:
        raise HTTPException(413, "Clipboard payload exceeds 1MB limit")
    await write_clipboard(state.display, body.text)
    return body
