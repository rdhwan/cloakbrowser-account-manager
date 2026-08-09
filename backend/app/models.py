import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import EmailStr
from sqlalchemy import DateTime, JSON, Text
from sqlmodel import Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# User models (unchanged)
# ---------------------------------------------------------------------------


class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class UserUpdate(UserBase):
    email: EmailStr | None = Field(default=None, max_length=255)  # type: ignore
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    sites: list["Site"] = Relationship(back_populates="owner", cascade_delete=True)
    api_keys: list["ApiKey"] = Relationship(back_populates="owner", cascade_delete=True)


class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class AccountStatus(str, Enum):
    active = "active"
    suspended = "suspended"
    banned = "banned"


class BrowserStatus(str, Enum):
    stopped = "stopped"
    starting = "starting"
    running = "running"
    error = "error"


class Platform(str, Enum):
    windows = "windows"
    macos = "macos"
    linux = "linux"


class HumanPreset(str, Enum):
    default = "default"
    careful = "careful"


class ColorScheme(str, Enum):
    light = "light"
    dark = "dark"
    no_preference = "no-preference"


# ---------------------------------------------------------------------------
# Site
# ---------------------------------------------------------------------------


class SiteBase(SQLModel):
    name: str = Field(max_length=255)
    url: str = Field(max_length=2048)
    icon_url: str | None = Field(default=None, max_length=2048)
    rotation_enabled: bool = False
    max_concurrency: int = Field(default=5, ge=1, le=100)
    idle_timeout_seconds: int = Field(default=300, ge=-1)
    notes: str | None = Field(default=None, sa_type=Text)


class SiteCreate(SiteBase):
    pass


class SiteUpdate(SQLModel):
    name: str | None = Field(default=None, max_length=255)
    url: str | None = Field(default=None, max_length=2048)
    icon_url: str | None = Field(default=None, max_length=2048)
    rotation_enabled: bool | None = None
    max_concurrency: int | None = Field(default=None, ge=1, le=100)
    idle_timeout_seconds: int | None = Field(default=None, ge=-1)
    notes: str | None = None


class Site(SiteBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    owner: User | None = Relationship(back_populates="sites")
    accounts: list["Account"] = Relationship(back_populates="site", cascade_delete=True)


class SitePublic(SiteBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None


class SitePublicWithStats(SitePublic):
    account_count: int = 0
    running_count: int = 0


class SitesPublic(SQLModel):
    data: list[SitePublicWithStats]
    count: int


# ---------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------


class AccountBase(SQLModel):
    label: str = Field(max_length=255)
    username: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, sa_type=Text)
    status: AccountStatus = AccountStatus.active
    tags: list[str] = Field(default_factory=list, sa_type=JSON)


class AccountCreate(AccountBase):
    pass


class AccountUpdate(SQLModel):
    label: str | None = Field(default=None, max_length=255)
    username: str | None = Field(default=None, max_length=255)
    notes: str | None = None
    status: AccountStatus | None = None
    tags: list[str] | None = None


class Account(AccountBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    site_id: uuid.UUID = Field(
        foreign_key="site.id", nullable=False, ondelete="CASCADE"
    )
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    updated_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))  # type: ignore
    site: Site | None = Relationship(back_populates="accounts")
    profile: Optional["CloakProfile"] = Relationship(
        back_populates="account", cascade_delete=True
    )


class AccountPublic(AccountBase):
    id: uuid.UUID
    site_id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    is_running: bool = False


class AccountsPublic(SQLModel):
    data: list[AccountPublic]
    count: int


class BulkStatusUpdate(SQLModel):
    account_ids: list[uuid.UUID]
    status: AccountStatus


# ---------------------------------------------------------------------------
# CloakProfile
# ---------------------------------------------------------------------------


class CloakProfileBase(SQLModel):
    name: str = Field(default="", max_length=255)
    # Fingerprint
    user_agent: str | None = Field(default=None, max_length=512)
    locale: str | None = Field(default=None, max_length=32)
    timezone: str | None = Field(default=None, max_length=64)
    screen_width: int | None = Field(default=1920)
    screen_height: int | None = Field(default=1080)
    proxy: str | None = Field(default=None, max_length=1024)
    # Launch config
    user_data_dir: str | None = Field(default=None, max_length=1024)
    launch_args: list[str] = Field(default_factory=list, sa_type=JSON)
    auto_launch: bool = False
    # Cookies (JSON blob)
    cookies: list[dict] = Field(default_factory=list, sa_type=JSON)
    # Extended fingerprint
    fingerprint_seed: int | None = Field(default=None, ge=10000, le=99999)
    platform: Platform = Platform.windows
    gpu_vendor: str | None = Field(default=None, max_length=128)
    gpu_renderer: str | None = Field(default=None, max_length=255)
    hardware_concurrency: int | None = Field(default=None, ge=1, le=64)
    # Humanization
    humanize: bool = True
    human_preset: HumanPreset = HumanPreset.default
    # Launch
    headless: bool = False
    # Features
    geoip: bool = True
    clipboard_sync: bool = True
    color_scheme: ColorScheme = ColorScheme.light


class CloakProfileCreate(CloakProfileBase):
    pass


class CloakProfileUpdate(SQLModel):
    name: str | None = Field(default=None, max_length=255)
    user_agent: str | None = None
    locale: str | None = None
    timezone: str | None = None
    screen_width: int | None = None
    screen_height: int | None = None
    proxy: str | None = None
    user_data_dir: str | None = None
    launch_args: list[str] | None = None
    auto_launch: bool | None = None
    cookies: list[dict] | None = None
    fingerprint_seed: int | None = None
    platform: Platform | None = None
    gpu_vendor: str | None = None
    gpu_renderer: str | None = None
    hardware_concurrency: int | None = None
    humanize: bool | None = None
    human_preset: HumanPreset | None = None
    headless: bool | None = None
    geoip: bool | None = None
    clipboard_sync: bool | None = None
    color_scheme: ColorScheme | None = None


class CloakProfile(CloakProfileBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(
        foreign_key="account.id", nullable=False, ondelete="CASCADE", unique=True
    )
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    updated_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    account: Account | None = Relationship(back_populates="profile")


class CloakProfilePublic(SQLModel):
    id: uuid.UUID
    account_id: uuid.UUID
    name: str
    user_agent: str | None = None
    locale: str | None = None
    timezone: str | None = None
    screen_width: int | None = 1920
    screen_height: int | None = 1080
    proxy: str | None = None  # masked
    user_data_dir: str | None = None
    launch_args: list[str] = []
    auto_launch: bool = False
    cookies: list[dict] = []
    fingerprint_seed: int | None = None
    platform: Platform = Platform.windows
    gpu_vendor: str | None = None
    gpu_renderer: str | None = None
    hardware_concurrency: int | None = None
    humanize: bool = True
    human_preset: HumanPreset = HumanPreset.default
    headless: bool = False
    geoip: bool = True
    clipboard_sync: bool = True
    color_scheme: ColorScheme = ColorScheme.light
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------------------
# ApiKey
# ---------------------------------------------------------------------------


class ApiKey(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    name: str = Field(max_length=255)
    key_prefix: str = Field(max_length=8)
    key_hash: str = Field(min_length=64, max_length=64)
    scopes: list[str] = Field(default_factory=list, sa_type=JSON)
    last_used_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))  # type: ignore
    expires_at: datetime | None = Field(
        default=None, sa_type=DateTime(timezone=True)  # type: ignore
    )
    is_active: bool = True
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    owner: User | None = Relationship(back_populates="api_keys")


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
    full_key: str  # returned ONCE at creation, never stored


class ApiKeysPublic(SQLModel):
    data: list[ApiKeyPublic]
    count: int


# ---------------------------------------------------------------------------
# Browser status response
# ---------------------------------------------------------------------------


class BrowserStatusResponse(SQLModel):
    account_id: uuid.UUID
    status: BrowserStatus
    cdp_port: int | None = None
    vnc_port: int | None = None
    display: int | None = None
    cdp_url: str | None = None
    cdp_http_url: str | None = None


# ---------------------------------------------------------------------------
# Rotation
# ---------------------------------------------------------------------------


class RotationResponse(SQLModel):
    account_id: uuid.UUID
    label: str
    cdp_url: str  # HTTP base for connect_over_cdp(): http://host/api/v1/accounts/{id}/cdp/json
    cdp_ws_url: str  # Full WebSocket URL with auth: ws://host/api/v1/accounts/{id}/cdp/ws?token=...
    cdp_http_url: str  # HTTP base for connect_over_cdp(): http://host/api/v1/accounts/{id}/cdp/json
    browser_status: BrowserStatus
    idle_timeout_seconds: int
    idle_resets_at: datetime | None = None
    lock_id: str | None = None
    lock_expires_at: datetime | None = None


class RotationAccountStatus(SQLModel):
    account_id: uuid.UUID
    label: str
    status: AccountStatus
    browser_status: BrowserStatus
    cdp_url: str | None = None


class RotationAvailability(SQLModel):
    total: int
    locked: int
    available: int


# ---------------------------------------------------------------------------
# Generic
# ---------------------------------------------------------------------------


class Message(SQLModel):
    message: str


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)
