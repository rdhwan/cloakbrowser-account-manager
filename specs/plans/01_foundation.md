# Plan 01 — Foundation: Engine Port + Data Model Migration

## Goal

Replace `Item` boilerplate with real data models. Port `BrowserManager` +
`VncManager` from `examples/` into `backend/app/services/` as internal
services. Create Alembic migration.

## Scope

Backend only. No new API routes yet.

## Steps

### 1. Port Browser Engine

Create `backend/app/services/`:

```
backend/app/services/
  __init__.py
  browser_manager.py
  vnc_manager.py
  clipboard_service.py
```

**`browser_manager.py`** — `BrowserManager` class:
- In-memory `dict[UUID, RuntimeState]` where:
  ```python
  @dataclass
  class RuntimeState:
      pid: int
      display: int
      cdp_port: int    # range 5100–5199
      vnc_port: int    # range 6100–6199
      timer: asyncio.TimerHandle | None = None
  ```
- Methods: `async start(profile: CloakProfile) → RuntimeState`, `async stop(account_id: UUID)`, `get_status(account_id: UUID) → str` returns `"stopped" | "starting" | "running" | "error"`
- `try/finally` around every `subprocess.Popen` — display slot returned on every exit path
- On `__init__`: scan `/tmp/.X{N}-lock`, kill orphan `cloakbrowser`/`Xvnc` processes from prior crashes
- CDP port pool: `5100`–`5199` (100 slots); display base `:100`
- `ponytail: in-process dict, fine for single-worker; use Redis if multi-process needed`

**`vnc_manager.py`** — `VncManager` class:
- Allocate display numbers from pool (base offset 100)
- Launch KasmVNC `Xvnc` with `-SecurityTypes None`
- WS port = `6100 + display_offset`
- Return display + ws_port; caller responsible for releasing on stop

**`clipboard_service.py`** — helpers:
```python
async def read_clipboard(display: int) -> str   # xclip -o -selection clipboard
async def write_clipboard(display: int, text: str) -> None  # xclip -i -selection clipboard
```
- `asyncio.wait_for(..., timeout=3.0)` on every call
- Max payload: 1 MB guard

**Singleton pattern in `main.py`:**
```python
# backend/app/main.py — add at startup
from app.services.browser_manager import BrowserManager
browser_manager = BrowserManager()

@app.on_event("startup")
async def startup():
    await browser_manager.cleanup_orphans()
```

### 2. Replace `Item` model → new models

Edit `backend/app/models.py`. Remove all `Item*` classes. Remove `items`
relationship from `User`. Add:

```python
# --- Enums ---
class AccountStatus(str, Enum): active = "active"; suspended = "suspended"; banned = "banned"
class Platform(str, Enum): windows = "windows"; macos = "macos"; linux = "linux"
class HumanPreset(str, Enum): default = "default"; careful = "careful"
class ColorScheme(str, Enum): light = "light"; dark = "dark"; no_preference = "no-preference"

# --- Site ---
class SiteBase(SQLModel):
    name: str = Field(max_length=255)
    url: str = Field(max_length=2048)
    icon_url: str | None = None
    rotation_enabled: bool = False
    max_concurrency: int = Field(default=5, ge=1)
    idle_timeout_seconds: int = Field(default=300, ge=0)

class SiteCreate(SiteBase): pass
class SiteUpdate(SQLModel):  # all optional
    name: str | None = None; url: str | None = None; icon_url: str | None = None
    rotation_enabled: bool | None = None; max_concurrency: int | None = None
    idle_timeout_seconds: int | None = None
class Site(SiteBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(foreign_key="user.id", nullable=False, ondelete="CASCADE")
    created_at: datetime | None = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))
    accounts: list["Account"] = Relationship(back_populates="site", cascade_delete=True)
class SitePublic(SiteBase): id: uuid.UUID; owner_id: uuid.UUID; created_at: datetime | None = None
class SitesPublic(SQLModel): data: list[SitePublic]; count: int

# --- Account ---
class AccountBase(SQLModel):
    label: str = Field(max_length=255)
    username: str | None = Field(default=None, max_length=255)
    notes: str | None = None
    status: AccountStatus = AccountStatus.active
class AccountCreate(AccountBase): pass
class AccountUpdate(SQLModel):  # all optional
    label: str | None = None; username: str | None = None
    notes: str | None = None; status: AccountStatus | None = None
class Account(AccountBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    site_id: uuid.UUID = Field(foreign_key="site.id", nullable=False, ondelete="CASCADE")
    owner_id: uuid.UUID = Field(foreign_key="user.id", nullable=False, ondelete="CASCADE")
    created_at: datetime | None = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))
    updated_at: datetime | None = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))
    site: Site | None = Relationship(back_populates="accounts")
    profile: "CloakProfile | None" = Relationship(back_populates="account", cascade_delete=True)
class AccountPublic(AccountBase): id: uuid.UUID; site_id: uuid.UUID; owner_id: uuid.UUID
    created_at: datetime | None = None; updated_at: datetime | None = None
class AccountsPublic(SQLModel): data: list[AccountPublic]; count: int

# --- CloakProfile ---
class CloakProfileBase(SQLModel):
    fingerprint_seed: int | None = Field(default=None, ge=10000, le=99999)
    proxy: str | None = None          # stored encrypted; masked on read
    timezone: str | None = Field(default=None, max_length=64)
    locale: str | None = Field(default=None, max_length=16)
    platform: Platform = Platform.windows
    user_agent: str | None = None
    screen_width: int = 1920
    screen_height: int = 1080
    gpu_vendor: str | None = None
    gpu_renderer: str | None = None
    hardware_concurrency: int | None = None
    humanize: bool = True
    human_preset: HumanPreset = HumanPreset.default
    headless: bool = False
    geoip: bool = True
    clipboard_sync: bool = True
    auto_launch: bool = False
    color_scheme: ColorScheme = ColorScheme.light
    launch_args: list[str] = Field(default_factory=list, sa_type=JSON)
    notes: str | None = None
    user_data_dir: str | None = None
class CloakProfileCreate(CloakProfileBase): pass
class CloakProfileUpdate(SQLModel):  # all optional — mirror CloakProfileBase fields as Optional
    ...
class CloakProfile(CloakProfileBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", unique=True, nullable=False, ondelete="CASCADE")
    name: str = Field(max_length=255)
    updated_at: datetime | None = Field(default_factory=get_datetime_utc, sa_type=DateTime(timezone=True))
    account: Account | None = Relationship(back_populates="profile")
    tags: list["ProfileTag"] = Relationship(back_populates="profile", cascade_delete=True)
class CloakProfilePublic(CloakProfileBase):   # proxy field overridden → masked
    id: uuid.UUID; account_id: uuid.UUID; name: str; updated_at: datetime | None = None
    proxy: str | None = None  # masked: "***@host:port" or None
    tags: list["ProfileTagPublic"] = []

# --- ProfileTag ---
class ProfileTag(SQLModel, table=True):
    profile_id: uuid.UUID = Field(foreign_key="cloakprofile.id", primary_key=True, ondelete="CASCADE")
    tag: str = Field(primary_key=True, max_length=64)
    color: str = Field(max_length=32)
    profile: CloakProfile | None = Relationship(back_populates="tags")
class ProfileTagCreate(SQLModel): tag: str; color: str
class ProfileTagPublic(SQLModel): tag: str; color: str

# --- Misc response models ---
class Message(SQLModel): message: str
class BulkStatusRequest(SQLModel): account_ids: list[uuid.UUID]; status: AccountStatus
class BulkStatusResponse(SQLModel): updated_count: int
```

Update `User` model — remove `items` relationship, add `sites` + `accounts`:
```python
sites: list["Site"] = Relationship(back_populates=None, cascade_delete=True)
accounts: list["Account"] = Relationship(back_populates=None, cascade_delete=True)
```

### 3. Alembic migration

```bash
cd backend
uv run alembic revision --autogenerate -m "replace_item_with_site_account_profile"
# Review generated migration — verify:
#   - items table DROP
#   - site, account, cloakprofile, profiletag tables CREATE
#   - FK constraints + cascade rules correct
uv run alembic upgrade head
```

### 4. Update `crud.py`

Remove all `Item` CRUD functions. Keep `get_user_by_email`, `create_user`,
`update_user`. Add stubs (implemented in Plan 02):
```python
# TODO(plan-02): get_sites, create_site, update_site, delete_site
# TODO(plan-02): get_accounts, create_account, update_account, delete_account
# TODO(plan-03): get_profile, upsert_profile
```

### 5. Update `api/main.py` and `api/routes/`

- Remove `items` router import from `api/main.py`
- Delete `api/routes/items.py`

### 6. Update `initial_data.py`

Remove any `Item` references. Ensure initial superuser creation still works.

## Verification

```bash
cd backend
uv run python -c "from app.models import Site, Account, CloakProfile, ProfileTag, AccountStatus; print('models OK')"
uv run python -c "from app.services.browser_manager import BrowserManager; print('engine OK')"
uv run alembic check   # should print "No new upgrade operations detected"
uv run pytest app/tests/ -x -q  # auth tests must still pass
```

## Commit

```bash
git add -A
git commit -m "feat(foundation): port browser engine, replace Item with Site/Account/CloakProfile models"
```
