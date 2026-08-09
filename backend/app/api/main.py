from fastapi import APIRouter

from app.api.routes import accounts, admin, api_keys, browser, cdp, clipboard, health, lock, login, private, profiles, rotation, sites, users, utils, vnc
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(sites.router)
api_router.include_router(accounts.router)
api_router.include_router(profiles.router)
api_router.include_router(vnc.router)
api_router.include_router(browser.router)
api_router.include_router(api_keys.router)
api_router.include_router(cdp.router)
api_router.include_router(clipboard.router)
api_router.include_router(rotation.router)
api_router.include_router(lock.router)
api_router.include_router(admin.router)

if settings.ENVIRONMENT == "local":
    api_router.include_router(private.router)
