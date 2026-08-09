import logging
import traceback
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlmodel import Session, select
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.core.db import engine
from app.core.encryption import get_fernet
from app.services.browser_manager import BrowserManager

logger = logging.getLogger("cloakbrowser.main")


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[type-arg]
    # Fail fast if ENCRYPTION_KEY is missing or invalid
    get_fernet()

    bm = BrowserManager()
    app.state.browser_manager = bm
    await bm.cleanup_orphans()

    # Auto-launch accounts flagged for boot
    # ponytail: _profile_data imported here to avoid module-level circular risk
    from app.api.routes.browser import _profile_data
    from app.models import Account, AccountStatus, CloakProfile

    with Session(engine) as session:
        # auto_launch lives on CloakProfile, not Account — join required
        accounts = session.exec(
            select(Account)
            .join(CloakProfile, CloakProfile.account_id == Account.id)
            .where(
                CloakProfile.auto_launch == True,  # noqa: E712
                Account.status == AccountStatus.active,
            )
        ).all()

    for account in accounts:
        try:
            await bm.start(account.id, _profile_data(account))
            logger.info("Auto-launched account=%s", account.id)
        except Exception as exc:
            logger.warning("Auto-launch failed account=%s: %s", account.id, exc)

    yield

    await bm.stop_all()


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=lifespan,
)

# Set all CORS enabled origins
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(api_router, prefix=settings.API_V1_STR)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    error_id = str(uuid.uuid4())
    logger.error(
        "Unhandled exception error_id=%s path=%s",
        error_id,
        request.url.path,
        exc_info=exc,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error_id": error_id},
    )
