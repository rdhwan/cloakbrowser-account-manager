import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, SessionDep
from app.crud import (
    create_api_key,
    delete_api_key,
    get_api_key_by_id,
    get_api_keys,
    update_api_key,
)
from app.models import ApiKeyCreate, ApiKeyCreated, ApiKeyPublic, ApiKeysPublic, ApiKeyUpdate, Message

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


@router.get("/", response_model=ApiKeysPublic)
def read_api_keys(session: SessionDep, current_user: CurrentUser) -> Any:
    """
    Retrieve API keys for the current user.
    """
    keys, count = get_api_keys(session=session, owner_id=current_user.id)
    return ApiKeysPublic(data=keys, count=count)


@router.post("/", response_model=ApiKeyCreated, status_code=201)
def create_api_key_route(
    *, session: SessionDep, current_user: CurrentUser, key_in: ApiKeyCreate
) -> Any:
    """
    Create a new API key. Returns the full key once — store it securely.
    """
    return create_api_key(session=session, key_in=key_in, owner_id=current_user.id)


@router.get("/{key_id}", response_model=ApiKeyPublic)
def read_api_key(
    session: SessionDep, current_user: CurrentUser, key_id: uuid.UUID
) -> Any:
    """
    Get API key by ID.
    """
    key = get_api_key_by_id(session=session, key_id=key_id, owner_id=current_user.id)
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    return key


@router.patch("/{key_id}", response_model=ApiKeyPublic)
def update_api_key_route(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    key_id: uuid.UUID,
    key_in: ApiKeyUpdate,
) -> Any:
    """
    Update an API key's name, active status, or expiry.
    """
    key = get_api_key_by_id(session=session, key_id=key_id, owner_id=current_user.id)
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    return update_api_key(session=session, key=key, key_in=key_in)


@router.delete("/{key_id}")
def delete_api_key_route(
    session: SessionDep, current_user: CurrentUser, key_id: uuid.UUID
) -> Message:
    """
    Delete an API key.
    """
    key = get_api_key_by_id(session=session, key_id=key_id, owner_id=current_user.id)
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    delete_api_key(session=session, key=key)
    return Message(message="API key deleted successfully")
