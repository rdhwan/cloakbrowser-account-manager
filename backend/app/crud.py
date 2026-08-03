"""CRUD functions for all models."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session, select, func

from app.core.api_keys import generate_api_key
from app.core.encryption import encrypt, mask_proxy
from app.core.security import get_password_hash, verify_password
from app.models import (
    Account,
    AccountCreate,
    AccountStatus,
    AccountUpdate,
    ApiKey,
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyUpdate,
    CloakProfile,
    CloakProfileCreate,
    CloakProfileUpdate,
    Site,
    SiteCreate,
    SiteUpdate,
    User,
    UserCreate,
    UserUpdate,
)


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------

def create_user(*, session: Session, user_create: UserCreate) -> User:
    db_obj = User.model_validate(
        user_create, update={"hashed_password": get_password_hash(user_create.password)}
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> Any:
    user_data = user_in.model_dump(exclude_unset=True)
    extra_data = {}
    if "password" in user_data:
        extra_data["hashed_password"] = get_password_hash(user_data["password"])
    db_user.sqlmodel_update(user_data, update=extra_data)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user


def get_user_by_email(*, session: Session, email: str) -> User | None:
    return session.exec(select(User).where(User.email == email)).first()


DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$MjQyZWE1MzBjYjJlZTI0Yw$YTU4NGM5ZTZmYjE2NzZlZjY0ZWY3ZGRkY2U2OWFjNjk"


def authenticate(*, session: Session, email: str, password: str) -> User | None:
    db_user = get_user_by_email(session=session, email=email)
    if not db_user:
        verify_password(password, DUMMY_HASH)
        return None
    verified, updated_hash = verify_password(password, db_user.hashed_password)
    if not verified:
        return None
    if updated_hash:
        db_user.hashed_password = updated_hash
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
    return db_user


# ---------------------------------------------------------------------------
# Site
# ---------------------------------------------------------------------------

def get_sites(session: Session, owner_id: uuid.UUID, skip: int = 0, limit: int = 100) -> tuple[list[Site], int]:
    stmt = select(Site).where(Site.owner_id == owner_id).offset(skip).limit(limit)
    sites = list(session.exec(stmt).all())
    count_stmt = select(func.count()).select_from(Site).where(Site.owner_id == owner_id)
    count = session.exec(count_stmt).one()
    return sites, count


def get_site(session: Session, site_id: uuid.UUID, owner_id: uuid.UUID) -> Site | None:
    return session.exec(
        select(Site).where(Site.id == site_id, Site.owner_id == owner_id)
    ).first()


def create_site(session: Session, site_in: SiteCreate, owner_id: uuid.UUID) -> Site:
    site = Site.model_validate(site_in, update={"owner_id": owner_id})
    session.add(site)
    session.commit()
    session.refresh(site)
    return site


def update_site(session: Session, site: Site, site_in: SiteUpdate) -> Site:
    site.sqlmodel_update(site_in.model_dump(exclude_unset=True))
    session.add(site)
    session.commit()
    session.refresh(site)
    return site


def delete_site(session: Session, site: Site) -> None:
    session.delete(site)
    session.commit()


# ---------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------

def get_accounts(
    session: Session, site_id: uuid.UUID, owner_id: uuid.UUID, skip: int = 0, limit: int = 100
) -> tuple[list[Account], int]:
    stmt = (
        select(Account)
        .where(Account.site_id == site_id, Account.owner_id == owner_id)
        .offset(skip)
        .limit(limit)
    )
    accounts = list(session.exec(stmt).all())
    count = session.exec(
        select(func.count()).select_from(Account).where(
            Account.site_id == site_id, Account.owner_id == owner_id
        )
    ).one()
    return accounts, count


def get_account(session: Session, account_id: uuid.UUID, owner_id: uuid.UUID) -> Account | None:
    return session.exec(
        select(Account).where(Account.id == account_id, Account.owner_id == owner_id)
    ).first()


def create_account(
    session: Session, account_in: AccountCreate, site_id: uuid.UUID, owner_id: uuid.UUID
) -> Account:
    account = Account.model_validate(
        account_in, update={"site_id": site_id, "owner_id": owner_id}
    )
    session.add(account)
    session.commit()
    session.refresh(account)
    # Auto-create empty CloakProfile
    profile = CloakProfile(account_id=account.id, name=account.label)
    session.add(profile)
    session.commit()
    return account


def update_account(session: Session, account: Account, account_in: AccountUpdate) -> Account:
    data = account_in.model_dump(exclude_unset=True)
    account.sqlmodel_update(data)
    account.updated_at = datetime.now(timezone.utc)
    # Update profile name if label changed
    if "label" in data and account.profile:
        account.profile.name = data["label"]
        session.add(account.profile)
    session.add(account)
    session.commit()
    session.refresh(account)
    return account


def delete_account(session: Session, account: Account) -> None:
    # Clean up user data dir if set
    if account.profile and account.profile.user_data_dir:
        import shutil
        shutil.rmtree(account.profile.user_data_dir, ignore_errors=True)
    session.delete(account)
    session.commit()


def bulk_update_account_status(
    session: Session, account_ids: list[uuid.UUID], status: AccountStatus, owner_id: uuid.UUID
) -> int:
    rows = session.exec(
        select(Account).where(
            Account.id.in_(account_ids), Account.owner_id == owner_id  # type: ignore[attr-defined]
        )
    ).all()
    for row in rows:
        row.status = status
        session.add(row)
    session.commit()
    return len(rows)


# ---------------------------------------------------------------------------
# CloakProfile
# ---------------------------------------------------------------------------

def get_profile(session: Session, account_id: uuid.UUID, owner_id: uuid.UUID) -> CloakProfile | None:
    return session.exec(
        select(CloakProfile)
        .join(Account, CloakProfile.account_id == Account.id)
        .where(CloakProfile.account_id == account_id, Account.owner_id == owner_id)
    ).first()


def upsert_profile(
    session: Session,
    account_id: uuid.UUID,
    profile_in: CloakProfileCreate | CloakProfileUpdate,
    owner_id: uuid.UUID,
) -> CloakProfile:
    account = get_account(session, account_id, owner_id)
    if not account:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Account not found")

    profile = get_profile(session, account_id, owner_id)
    data = profile_in.model_dump(exclude_unset=True)

    # Encrypt proxy on write if present and not already encrypted
    if "proxy" in data and data["proxy"]:
        try:
            from app.core.encryption import decrypt
            decrypt(data["proxy"])  # already encrypted if this succeeds
        except Exception:
            data["proxy"] = encrypt(data["proxy"])

    if profile is None:
        profile = CloakProfile(account_id=account_id, **data)
    else:
        data["updated_at"] = datetime.now(timezone.utc)
        profile.sqlmodel_update(data)

    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile


def profile_to_public(profile: CloakProfile) -> dict:
    """Return profile dict with proxy masked."""
    d = profile.model_dump()
    if d.get("proxy"):
        try:
            from app.core.encryption import decrypt
            raw = decrypt(d["proxy"])
            d["proxy"] = mask_proxy(raw)
        except Exception:
            d["proxy"] = "***"
    return d


# ---------------------------------------------------------------------------
# ApiKey
# ---------------------------------------------------------------------------

def get_api_keys(session: Session, owner_id: uuid.UUID) -> tuple[list[ApiKey], int]:
    keys = list(session.exec(select(ApiKey).where(ApiKey.owner_id == owner_id)).all())
    return keys, len(keys)


def create_api_key(session: Session, key_in: ApiKeyCreate, owner_id: uuid.UUID) -> ApiKeyCreated:
    full_key, key_prefix, key_hash = generate_api_key()
    db_key = ApiKey(
        owner_id=owner_id,
        name=key_in.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=key_in.scopes,
        expires_at=key_in.expires_at,
    )
    session.add(db_key)
    session.commit()
    session.refresh(db_key)
    return ApiKeyCreated(
        id=db_key.id,
        name=db_key.name,
        key_prefix=db_key.key_prefix,
        scopes=db_key.scopes,
        last_used_at=db_key.last_used_at,
        expires_at=db_key.expires_at,
        is_active=db_key.is_active,
        created_at=db_key.created_at,
        full_key=full_key,
    )


def get_api_key_by_id(session: Session, key_id: uuid.UUID, owner_id: uuid.UUID) -> ApiKey | None:
    return session.exec(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.owner_id == owner_id)
    ).first()


def update_api_key(session: Session, key: ApiKey, key_in: ApiKeyUpdate) -> ApiKey:
    key.sqlmodel_update(key_in.model_dump(exclude_unset=True))
    session.add(key)
    session.commit()
    session.refresh(key)
    return key


def delete_api_key(session: Session, key: ApiKey) -> None:
    session.delete(key)
    session.commit()


def authenticate_api_key(session: Session, raw_key: str) -> ApiKey | None:
    """Validate raw API key, update last_used_at, return key or None."""
    from app.core.api_keys import hash_api_key
    key_hash = hash_api_key(raw_key)
    key = session.exec(
        select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active == True)  # noqa: E712
    ).first()
    if not key:
        return None
    if key.expires_at and key.expires_at < datetime.now(timezone.utc):
        return None
    key.last_used_at = datetime.now(timezone.utc)
    session.add(key)
    session.commit()
    return key
