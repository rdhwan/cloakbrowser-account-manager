from collections.abc import Generator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Query, Request, WebSocket, WebSocketException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.models import TokenPayload, User
from app.services.browser_manager import BrowserManager

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)


def get_browser_manager(request: Request) -> BrowserManager:
    return request.app.state.browser_manager  # type: ignore[no-any-return]


BrowserManagerDep = Annotated[BrowserManager, Depends(get_browser_manager)]


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except (InvalidTokenError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user


async def get_current_user_or_api_key(
    request: Request,
    session: SessionDep,
) -> User:
    """JWT bearer or API key (Authorization: Bearer cbm_...)."""
    from app.crud import authenticate_api_key
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:]
        # API key if prefixed with cbm_
        if token.startswith("cbm_"):
            key = authenticate_api_key(session, token)
            if key:
                user = session.get(User, key.owner_id)
                if user and user.is_active:
                    return user
            raise HTTPException(status_code=401, detail="Invalid API key")
        # Otherwise try JWT
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[security.ALGORITHM])
            token_data = TokenPayload(**payload)
            user = session.get(User, token_data.sub)
            if user and user.is_active:
                return user
        except (InvalidTokenError, ValidationError):
            pass
    raise HTTPException(status_code=401, detail="Not authenticated")


ApiKeyOrUser = Annotated[User, Depends(get_current_user_or_api_key)]


async def get_ws_user(
    websocket: WebSocket,
    session: SessionDep,
    token: str | None = Query(default=None),
) -> User:
    """Accept ?token= JWT or cookie 'access_token'. Close 4401 if invalid."""
    raw = token
    if not raw:
        raw = websocket.cookies.get("access_token")
    if not raw:
        raise WebSocketException(code=4401, reason="Unauthorized")
    if raw.startswith("cbm_"):
        from app.crud import authenticate_api_key
        api_key = authenticate_api_key(session, raw)
        if not api_key:
            raise WebSocketException(code=4401, reason="Unauthorized")
        user = session.get(User, api_key.owner_id)
    else:
        try:
            payload = jwt.decode(raw, settings.SECRET_KEY, algorithms=[security.ALGORITHM])
            token_data = TokenPayload(**payload)
        except (InvalidTokenError, ValidationError):
            raise WebSocketException(code=4401, reason="Unauthorized")
        user = session.get(User, token_data.sub)
    if not user or not user.is_active:
        raise WebSocketException(code=4401, reason="Unauthorized")
    return user
