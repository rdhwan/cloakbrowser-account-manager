# Plan 06 — API Keys + Account Rotation

## Goal

`ApiKey` model + CRUD routes for machine-to-machine auth. Account rotation
endpoint with lazy-launch and idle timer.

## Scope

Backend only.

## Steps

### 1. `models.py` — add `ApiKey`

```python
class ApiKey(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(foreign_key="user.id", nullable=False, ondelete="CASCADE")
    name: str = Field(max_length=255)
    key_prefix: str = Field(max_length=8)   # first 8 chars, shown in UI
    key_hash: str = Field(max_length=64)    # SHA-256 hex, never raw
    scopes: list[str] = Field(default_factory=list, sa_type=JSON)
    last_used_at: datetime | None = None
    expires_at: datetime | None = None
    is_active: bool = True
    created_at: datetime | None = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))

class ApiKeyCreate(SQLModel):
    name: str = Field(max_length=255)
    scopes: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None

class ApiKeyUpdate(SQLModel):
    name: str | None = None
    is_active: bool | None = None
    expires_at: datetime | None = None

class ApiKeyPublic(SQLModel):
    id: uuid.UUID
    name: str
    key_prefix: str
    scopes: list[str]
    last_used_at: datetime | None
    expires_at: datetime | None
    is_active: bool
    created_at: datetime | None

class ApiKeyCreated(ApiKeyPublic):
    full_key: str   # returned ONCE at creation, never stored

class ApiKeysPublic(SQLModel):
    data: list[ApiKeyPublic]
    count: int

class RotationResponse(SQLModel):
    account_id: uuid.UUID
    label: str
    cdp_url: str
    cdp_http_url: str
    browser_status: BrowserStatus
    idle_timeout_seconds: int
    idle_resets_at: datetime | None = None

class RotationAccountStatus(SQLModel):
    account_id: uuid.UUID
    label: str
    status: AccountStatus
    browser_status: BrowserStatus
    cdp_url: str | None = None
```

### 2. Alembic migration

```bash
cd backend
uv run alembic revision --autogenerate -m "add_apikey"
uv run alembic upgrade head
```

### 3. `core/security.py` or `core/api_keys.py` — key generation

```python
import hashlib, secrets

def generate_api_key() -> tuple[str, str, str]:
    """Returns (full_key, key_prefix, key_hash)"""
    raw = "cbm_" + secrets.token_urlsafe(40)
    prefix = raw[:8]
    key_hash = hashlib.sha256(raw.encode()).hexdigest()
    return raw, prefix, key_hash

def hash_api_key(full_key: str) -> str:
    return hashlib.sha256(full_key.encode()).hexdigest()
```

### 4. `api/deps.py` — dual auth (JWT + API key)

```python
async def get_current_user_or_api_key(
    request: Request,
    session: SessionDep,
    token: str = Depends(oauth2_scheme),
) -> User:
    # 1. Check Authorization header
    #    If starts with "cbm_": look up ApiKey by hash, verify active + not expired
    #    Update last_used_at (non-blocking, best-effort)
    #    Return key.owner (User)
    # 2. Otherwise: existing JWT flow
    # 3. Raise 401 if neither valid
```

Scoped reads enforcement:
```python
def require_scope(scope: str):
    def checker(user: User = Depends(get_current_user_or_api_key)) -> User:
        # if user auth came from API key, check key.scopes contains scope
        # JWT users always pass
        ...
    return checker
```

### 5. `api/routes/api_keys.py`

```python
router = APIRouter(prefix="/api-keys", tags=["api-keys"])

GET    /api-keys           → ApiKeysPublic (JWT only)
POST   /api-keys           → ApiKeyCreated (full_key returned once) (JWT only)
DELETE /api-keys/{id}      → Message (JWT only)
PATCH  /api-keys/{id}      → ApiKeyPublic (JWT only)
```

Management routes JWT-only — reject if authenticated via API key.

### 6. `api/routes/rotation.py`

```python
router = APIRouter(tags=["rotation"])

@router.get("/sites/{site_id}/rotate", response_model=RotationResponse)
async def rotate(
    site_id: UUID,
    account_id: UUID | None = Query(default=None),
    session: SessionDep,
    current_user: User = Depends(get_current_user_or_api_key),  # API key allowed
    bm: BrowserManagerDep,
):
    # 1. Load site, verify rotation_enabled, verify owner
    # 2. Get active accounts for site
    # 3. If account_id provided: pin to that account (skip round-robin)
    # 4. Else: round-robin index in memory (dict[site_id → int])
    #    ponytail: in-memory counter, resets on restart, fine for single-process
    # 5. Check max_concurrency: count running accounts; if at cap → 429
    # 6. If account browser running: reset idle timer
    # 7. If not running: await bm.start(account_id, profile)
    # 8. Set idle timer if idle_timeout_seconds > 0
    # 9. Return RotationResponse

@router.get("/sites/{site_id}/rotation/accounts", response_model=list[RotationAccountStatus])
async def rotation_accounts(
    site_id: UUID,
    session: SessionDep,
    current_user: User = Depends(get_current_user_or_api_key),
    bm: BrowserManagerDep,
):
    # List all active accounts + their live browser status

@router.patch("/sites/{site_id}/rotation/config", response_model=SitePublic)
def update_rotation_config(
    site_id: UUID,
    config: SiteUpdate,  # reuse: rotation_enabled, max_concurrency, idle_timeout_seconds
    session: SessionDep,
    current_user: CurrentUser,  # JWT only
):
```

Round-robin state: module-level `dict[UUID, int]` in rotation.py.
`ponytail: in-memory, resets on restart. Redis TTL if multi-process needed.`

Idle timer integration: call `bm.reset_idle_timer(account_id, site.idle_timeout_seconds)` (implemented in Plan 04).

### 7. Register routers

```python
from app.api.routes import api_keys, rotation
api_router.include_router(api_keys.router)
api_router.include_router(rotation.router)
```

### 8. Regenerate client

```bash
bash scripts/generate-client.sh
```

## Security

- Full API key returned exactly once at `POST /api-keys` — never stored raw
- SHA-256 hash only in DB; `key_prefix` for UI identification
- Expired keys rejected even if `is_active=True`
- API key routes: no management access — read-only client scope only
- JWT-only routes: check `request.state.auth_method == "jwt"` and 403 if API key

## Verification

```bash
cd backend
uv run pytest app/tests/ -x -q
# smoke:
# POST /api/v1/api-keys → {"full_key": "cbm_...", "key_prefix": "cbm_xxxx"}
# GET /api/v1/sites/{id}/rotate with "Authorization: Bearer cbm_..." → RotationResponse
```

## Commit

```bash
git add -A
git commit -m "feat(auth): API key management, account rotation with lazy-launch and idle timer"
```
