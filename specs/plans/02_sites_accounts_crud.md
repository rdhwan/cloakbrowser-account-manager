# Plan 02 — Sites & Accounts CRUD

## Goal

Full CRUD API for Sites and Accounts. Dashboard stats endpoint. Regenerate
frontend API client.

## Scope

Backend routes + crud functions. Frontend: regenerate client only (no UI yet).

## Steps

### 1. `crud.py` — Sites

```python
def get_sites(session: Session, owner_id: UUID, skip: int = 0, limit: int = 100) -> tuple[list[Site], int]
def get_site(session: Session, site_id: UUID, owner_id: UUID) -> Site | None
def create_site(session: Session, site_in: SiteCreate, owner_id: UUID) -> Site
def update_site(session: Session, site: Site, site_in: SiteUpdate) -> Site
    # use site.sqlmodel_update(site_in.model_dump(exclude_unset=True))
def delete_site(session: Session, site: Site) -> None
    # cascade handles accounts → profiles via FK; stop running browsers first
```

### 2. `crud.py` — Accounts

```python
def get_accounts(session: Session, site_id: UUID, owner_id: UUID, skip: int = 0, limit: int = 100) -> tuple[list[Account], int]
def get_account(session: Session, account_id: UUID, owner_id: UUID) -> Account | None
def create_account(session: Session, account_in: AccountCreate, site_id: UUID, owner_id: UUID) -> Account
    # after creating Account, auto-create empty CloakProfile(account_id=account.id, name=account.label)
def update_account(session: Session, account: Account, account_in: AccountUpdate) -> Account
    # also update linked CloakProfile.name if label changed
def delete_account(session: Session, account: Account) -> None
def bulk_update_account_status(session: Session, account_ids: list[UUID], status: AccountStatus, owner_id: UUID) -> int
    # UPDATE WHERE id IN (...) AND owner_id = owner_id; return rowcount
```

### 3. `api/routes/sites.py`

Add response model to `models.py`:
```python
class SitePublicWithStats(SitePublic):
    account_count: int = 0
    running_count: int = 0  # accounts with live RuntimeState in BrowserManager
```

Routes:
```
GET    /sites               → SitesPublic (use SitePublicWithStats items, include counts)
POST   /sites               → SitePublicWithStats  (201)
GET    /sites/{site_id}     → SitePublicWithStats
PATCH  /sites/{site_id}     → SitePublicWithStats
DELETE /sites/{site_id}     → Message
```

Delete handler must:
1. Fetch all account IDs for this site
2. For each: `await browser_manager.stop(account_id)` — non-raising
3. `session.delete(site)` — cascade does the rest

Inject `browser_manager` via `Annotated[BrowserManager, Depends(get_browser_manager)]`.
Add `get_browser_manager()` dep in `api/deps.py` — returns singleton from `app.state`.

### 4. `api/routes/accounts.py`

Add response models to `models.py`:
```python
class AccountPublicWithStatus(AccountPublic):
    is_running: bool = False

class AccountsPublicWithStatus(SQLModel):
    data: list[AccountPublicWithStatus]
    count: int
```

Routes:
```
GET    /sites/{site_id}/accounts     → AccountsPublicWithStatus
POST   /sites/{site_id}/accounts     → AccountPublicWithStatus  (201)
GET    /accounts/{id}                → AccountPublicWithStatus
PATCH  /accounts/{id}                → AccountPublicWithStatus
DELETE /accounts/{id}                → Message
PATCH  /accounts/bulk-status         → BulkStatusResponse
    body: BulkStatusRequest
```

Delete handler must:
1. `await browser_manager.stop(account.id)` — non-raising
2. Clean `user_data_dir` if set: `shutil.rmtree(profile.user_data_dir, ignore_errors=True)`
3. `session.delete(account)` — cascade removes profile + tags

`bulk-status` route: validate all `account_ids` belong to `current_user`; return `BulkStatusResponse(updated_count=N)`.

### 5. `api/routes/utils.py` — ensure status endpoint

```python
@router.get("/status", include_in_schema=True)
def health_check() -> dict:
    return {"status": "ok"}
```
Unauthenticated — no `CurrentUser` dep.

### 6. Register routers in `api/main.py`

```python
from app.api.routes import sites, accounts
api_router.include_router(sites.router, prefix="/sites", tags=["sites"])
api_router.include_router(accounts.router, tags=["accounts"])
```

### 7. `api/deps.py` — add BrowserManager dep

```python
from app.services.browser_manager import BrowserManager

def get_browser_manager(request: Request) -> BrowserManager:
    return request.app.state.browser_manager
```

### 8. `main.py` — attach singleton to app state

```python
from app.services.browser_manager import BrowserManager

@app.on_event("startup")
async def startup():
    app.state.browser_manager = BrowserManager()
    await app.state.browser_manager.cleanup_orphans()
```

### 9. Regenerate frontend client

```bash
bash scripts/generate-client.sh
```

## Verification

```bash
cd backend
uv run pytest app/tests/ -x -q          # existing auth tests pass
# smoke test (need running DB):
uv run uvicorn app.main:app --reload &
curl -s http://localhost:8000/api/v1/status | python3 -m json.tool
```

## Commit

```bash
git add -A
git commit -m "feat(crud): sites and accounts CRUD routes, regenerate API client"
```
