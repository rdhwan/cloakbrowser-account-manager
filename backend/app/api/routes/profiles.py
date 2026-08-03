"""CloakProfile upsert routes."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, SessionDep
from app.core.encryption import mask_proxy
from app.crud import get_account, get_profile, upsert_profile
from app.models import CloakProfileCreate, CloakProfilePublic, CloakProfileUpdate

router = APIRouter(prefix="/accounts", tags=["profiles"])


def _to_public(profile) -> CloakProfilePublic:  # type: ignore[no-untyped-def]
    d = profile.model_dump()
    if d.get("proxy"):
        try:
            from app.core.encryption import decrypt
            raw = decrypt(d["proxy"])
            d["proxy"] = mask_proxy(raw)
        except Exception:
            d["proxy"] = "***"
    return CloakProfilePublic(**d)


@router.get("/{account_id}/profile", response_model=CloakProfilePublic)
def get_profile_route(
    account_id: uuid.UUID, session: SessionDep, current_user: CurrentUser
) -> Any:
    profile = get_profile(session, account_id, current_user.id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return _to_public(profile)


@router.put("/{account_id}/profile", response_model=CloakProfilePublic)
def upsert_profile_route(
    account_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    profile_in: CloakProfileCreate,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    profile = upsert_profile(session, account_id, profile_in, current_user.id)
    return _to_public(profile)


@router.patch("/{account_id}/profile", response_model=CloakProfilePublic)
def patch_profile_route(
    account_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    profile_in: CloakProfileUpdate,
) -> Any:
    account = get_account(session, account_id, current_user.id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    profile = upsert_profile(session, account_id, profile_in, current_user.id)
    return _to_public(profile)
