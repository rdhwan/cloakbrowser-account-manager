# Plan 03 — CloakProfile CRUD + Proxy Encryption

## Goal

CloakProfile upsert API per account. Proxy password encrypted at rest via
Fernet. Profile tags embedded in profile responses.

## Scope

Backend only.

## Steps

### 1. Add `cryptography` dependency

Check `backend/pyproject.toml` — if `cryptography` not present, add it:
```toml
"cryptography>=42.0.0,<43.0.0",
```
Run `uv sync` in `backend/`.

### 2. Config + encryption module

Add to `backend/app/core/config.py` Settings:
```python
ENCRYPTION_KEY: str = ""  # Fernet key — generate once: Fernet.generate_key().decode()
```

Create `backend/app/core/encryption.py`:
```python
from cryptography.fernet import Fernet
from app.core.config import settings

# ponytail: module-level singleton, fine for single-process
_fernet: Fernet | None = None

def get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        _fernet = Fernet(settings.ENCRYPTION_KEY.encode())
    return _fernet

def encrypt(value: str) -> str:
    return get_fernet().encrypt(value.encode()).decode()

def decrypt(value: str) -> str:
    return get_fernet().decrypt(value.encode()).decode()

def mask_proxy(proxy: str) -> str:
    """Return host:port only — strip credentials."""
    # handles both http://user:pass@host:port and host:port:user:pass
    ...
```

Add to `.env.sample`:
```
ENCRYPTION_KEY=  # generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 3. CloakProfile proxy handling in models

`CloakProfile` DB model stores `proxy` as opaque encrypted string (existing
`proxy: str | None` field — no schema change needed, data encrypted on write).

`CloakProfilePublic.proxy` → always masked string via `mask_proxy()` or `None`.

Add `CloakProfileFull(CloakProfilePublic)` with `proxy: str | None` (decrypted)
— used only by browser launch internals, never returned via API.

### 4. `crud.py` — profile CRUD

```python
def get_profile(session: Session, account_id: UUID, owner_id: UUID) -> CloakProfile | None
    # join Account to verify owner

def upsert_profile(
    session: Session,
    account_id: UUID,
    profile_in: CloakProfileCreate | CloakProfileUpdate,
    owner_id: UUID,
) -> CloakProfile:
    # 1. Verify account.owner_id == owner_id
    # 2. If profile_in.proxy set and not already encrypted: encrypt it
    # 3. Set name = account.label
    # 4. INSERT or UPDATE (check if profile exists)
    # 5. Handle tags via set_profile_tags if tags provided

def get_profile_tags(session: Session, profile_id: UUID) -> list[ProfileTag]

def set_profile_tags(session: Session, profile_id: UUID, tags: list[ProfileTagCreate]) -> list[ProfileTag]:
    # delete existing, insert new — simple replace pattern
    # ponytail: replace-all beats merge for small tag sets
```

### 5. `api/routes/profiles.py`

```python
router = APIRouter(tags=["profiles"])

@router.get("/accounts/{id}/profile", response_model=CloakProfilePublic)
def get_profile(id: UUID, session: SessionDep, current_user: CurrentUser) -> Any:
    # returns masked proxy

@router.put("/accounts/{id}/profile", response_model=CloakProfilePublic)
def upsert_profile(id: UUID, profile_in: CloakProfileCreate, session: SessionDep, current_user: CurrentUser) -> Any:

@router.patch("/accounts/{id}/profile", response_model=CloakProfilePublic)
def patch_profile(id: UUID, profile_in: CloakProfileUpdate, session: SessionDep, current_user: CurrentUser) -> Any:
```

All three: verify account belongs to `current_user` before any DB write.
Return `CloakProfilePublic` with `proxy` masked and `tags` list embedded.

### 6. Register in `api/main.py`

```python
from app.api.routes import profiles
api_router.include_router(profiles.router)
```

### 7. Regenerate client

```bash
bash scripts/generate-client.sh
```

## Security

- Proxy field: encrypt on write, decrypt only in `BrowserManager.start()` (internal)
- List/public endpoints: always masked
- `ENCRYPTION_KEY` must be set in `.env` — startup should fail with clear message if empty

## Verification

```bash
cd backend
uv run python -c "
from app.core.encryption import encrypt, decrypt
assert decrypt(encrypt('http://user:pass@1.2.3.4:8080')) == 'http://user:pass@1.2.3.4:8080'
print('encryption OK')
"
uv run pytest app/tests/ -x -q
```

## Commit

```bash
git add -A
git commit -m "feat(profile): CloakProfile upsert routes, proxy encryption at rest"
```
