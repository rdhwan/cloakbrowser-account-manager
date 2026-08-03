"""Admin routes — superuser only."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import func
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models import Account, AccountsPublic, AccountPublic, Site, SitesPublic, SitePublic

router = APIRouter(prefix="/admin", tags=["admin"])


def _require_superuser(user: Any) -> None:
    if not user.is_superuser:
        raise HTTPException(status_code=403, detail="Superusers only")


@router.get("/accounts", response_model=AccountsPublic)
def admin_list_all_accounts(
    session: SessionDep,
    current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    _require_superuser(current_user)
    accounts = session.exec(select(Account).offset(skip).limit(limit)).all()
    count = session.exec(select(func.count()).select_from(Account)).one()
    return AccountsPublic(data=accounts, count=count)


@router.get("/sites", response_model=SitesPublic)
def admin_list_all_sites(
    session: SessionDep,
    current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    _require_superuser(current_user)
    sites = session.exec(select(Site).offset(skip).limit(limit)).all()
    count = session.exec(select(func.count()).select_from(Site)).one()
    return SitesPublic(data=sites, count=count)
