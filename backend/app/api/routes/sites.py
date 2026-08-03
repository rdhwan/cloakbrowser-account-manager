"""Sites CRUD routes."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import CurrentUser, SessionDep
from app.crud import (
    create_site,
    delete_site,
    get_accounts,
    get_site,
    get_sites,
    update_site,
)
from app.models import Message, SiteCreate, SitePublicWithStats, SitesPublic, SiteUpdate

router = APIRouter(prefix="/sites", tags=["sites"])


def _enrich(site, session, bm) -> SitePublicWithStats:  # type: ignore[no-untyped-def]
    accounts, account_count = get_accounts(session, site.id, site.owner_id)
    running_count = sum(1 for a in accounts if bm.get_status(a.id) == "running")
    return SitePublicWithStats(
        **site.model_dump(),
        account_count=account_count,
        running_count=running_count,
    )


def _get_bm(request: Request):  # type: ignore[no-untyped-def]
    return request.app.state.browser_manager


@router.get("/", response_model=SitesPublic)
def list_sites(request: Request, session: SessionDep, current_user: CurrentUser) -> Any:
    sites, count = get_sites(session, current_user.id)
    bm = _get_bm(request)
    return SitesPublic(data=[_enrich(s, session, bm) for s in sites], count=count)


@router.post("/", response_model=SitePublicWithStats, status_code=201)
def create_site_route(
    request: Request, session: SessionDep, current_user: CurrentUser, site_in: SiteCreate
) -> Any:
    site = create_site(session, site_in, current_user.id)
    return _enrich(site, session, _get_bm(request))


@router.get("/{site_id}", response_model=SitePublicWithStats)
def get_site_route(
    site_id: uuid.UUID, request: Request, session: SessionDep, current_user: CurrentUser
) -> Any:
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    return _enrich(site, session, _get_bm(request))


@router.patch("/{site_id}", response_model=SitePublicWithStats)
def update_site_route(
    site_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    current_user: CurrentUser,
    site_in: SiteUpdate,
) -> Any:
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    site = update_site(session, site, site_in)
    return _enrich(site, session, _get_bm(request))


@router.delete("/{site_id}", response_model=Message)
async def delete_site_route(
    site_id: uuid.UUID, request: Request, session: SessionDep, current_user: CurrentUser
) -> Any:
    site = get_site(session, site_id, current_user.id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    bm = _get_bm(request)
    accounts, _ = get_accounts(session, site_id, current_user.id)
    for account in accounts:
        await bm.stop(account.id)
    delete_site(session, site)
    return Message(message="Site deleted")
