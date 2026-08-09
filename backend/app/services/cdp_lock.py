from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

import redis.asyncio as aioredis

from app.core.config import settings

# ponytail: lazy singleton, no DI container needed — single process, single Redis target
_redis_client: aioredis.Redis | None = None  # type: ignore[type-arg]


async def get_redis() -> aioredis.Redis:  # type: ignore[type-arg]
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis_client


CDP_LOCK_KEY_PREFIX = "cdp_lock"
DEFAULT_LOCK_TTL = 120  # seconds

# Returns 1 if lock was owned and deleted, 0 otherwise
_RELEASE_SCRIPT = """
local val = redis.call('GET', KEYS[1])
if val == ARGV[1] then
    redis.call('DEL', KEYS[1])
    return 1
end
return 0
"""

# Returns 1 if lock was owned and TTL refreshed, 0 otherwise
_HEARTBEAT_SCRIPT = """
local val = redis.call('GET', KEYS[1])
if val == ARGV[1] then
    redis.call('EXPIRE', KEYS[1], ARGV[2])
    return 1
end
return 0
"""


@dataclass
class LockAcquired:
    lock_id: str
    expires_at: datetime


def lock_key(account_id: uuid.UUID) -> str:
    return f"{CDP_LOCK_KEY_PREFIX}:{account_id}"


async def acquire_lock(
    account_id: uuid.UUID,
    lock_id: str | None = None,
    ttl_seconds: int = DEFAULT_LOCK_TTL,
) -> LockAcquired | None:
    if lock_id is None:
        lock_id = str(uuid.uuid4())
    redis = await get_redis()
    key = lock_key(account_id)
    acquired = await redis.set(key, lock_id, nx=True, ex=ttl_seconds)
    if not acquired:
        return None
    return LockAcquired(
        lock_id=lock_id,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
    )


async def release_lock(
    account_id: uuid.UUID,
    lock_id: str,
) -> Literal["released", "not_found", "forbidden"]:
    redis = await get_redis()
    key = lock_key(account_id)
    result = await redis.eval(_RELEASE_SCRIPT, 1, key, lock_id)  # type: ignore[misc]
    if result == 1:
        return "released"
    # Script returned 0: either key is gone or owned by someone else
    exists = await redis.exists(key)
    return "forbidden" if exists else "not_found"


async def heartbeat_lock(
    account_id: uuid.UUID,
    lock_id: str,
    ttl_seconds: int = DEFAULT_LOCK_TTL,
) -> Literal["renewed", "not_found", "forbidden"]:
    redis = await get_redis()
    key = lock_key(account_id)
    result = await redis.eval(_HEARTBEAT_SCRIPT, 1, key, lock_id, ttl_seconds)  # type: ignore[misc]
    if result == 1:
        return "renewed"
    exists = await redis.exists(key)
    return "forbidden" if exists else "not_found"


async def lock_status(account_id: uuid.UUID) -> tuple[bool, datetime | None]:
    redis = await get_redis()
    key = lock_key(account_id)
    async with redis.pipeline(transaction=False) as pipe:
        pipe.get(key)
        pipe.ttl(key)
        value, ttl = await pipe.execute()
    if value is None:
        return False, None
    # ponytail: ttl <= 0 means key expired between GET and TTL; treat as unlocked
    if ttl <= 0:
        return False, None
    return True, datetime.now(timezone.utc) + timedelta(seconds=ttl)
