from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

import fakeredis.aioredis
import pytest

import app.services.cdp_lock as cdp_lock_mod
from app.services.cdp_lock import (
    LockAcquired,
    acquire_lock,
    heartbeat_lock,
    lock_status,
    release_lock,
)


def make_fake_redis() -> fakeredis.aioredis.FakeRedis:
    # ponytail: fresh server per call → full isolation, no shared state between tests
    return fakeredis.aioredis.FakeRedis(
        server=fakeredis.FakeServer(), decode_responses=True
    )


@pytest.fixture(autouse=True)
def patch_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = make_fake_redis()
    # Reset module-level singleton so get_redis() returns our fake instance
    monkeypatch.setattr(cdp_lock_mod, "_redis_client", fake)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------

def test_acquire_free() -> None:
    account_id = uuid.uuid4()
    result = run(acquire_lock(account_id))
    assert isinstance(result, LockAcquired)
    assert result.lock_id  # non-empty
    assert result.expires_at > datetime.now(timezone.utc)


def test_acquire_locked_409() -> None:
    account_id = uuid.uuid4()
    first = run(acquire_lock(account_id))
    assert isinstance(first, LockAcquired)
    second = run(acquire_lock(account_id))
    assert second is None


def test_release_correct_id() -> None:
    account_id = uuid.uuid4()
    lock = run(acquire_lock(account_id))
    assert isinstance(lock, LockAcquired)
    assert run(release_lock(account_id, lock.lock_id)) == "released"


def test_release_wrong_id() -> None:
    account_id = uuid.uuid4()
    run(acquire_lock(account_id))
    assert run(release_lock(account_id, "wrong-id")) == "forbidden"


def test_release_nonexistent() -> None:
    account_id = uuid.uuid4()
    assert run(release_lock(account_id, "any-id")) == "not_found"


def test_heartbeat_extends_ttl() -> None:
    account_id = uuid.uuid4()
    lock = run(acquire_lock(account_id, ttl_seconds=10))
    assert isinstance(lock, LockAcquired)

    assert run(heartbeat_lock(account_id, lock.lock_id, ttl_seconds=300)) == "renewed"

    locked, expires_at = run(lock_status(account_id))
    assert locked
    assert expires_at is not None
    # expires_at should now be ~300s out, well beyond the original 10s
    delta = (expires_at - datetime.now(timezone.utc)).total_seconds()
    assert delta > 100


def test_concurrent_acquire_one_wins() -> None:
    account_id = uuid.uuid4()

    async def race() -> tuple[LockAcquired | None, LockAcquired | None]:
        a, b = await asyncio.gather(
            acquire_lock(account_id),
            acquire_lock(account_id),
        )
        return a, b

    a, b = asyncio.run(race())
    results = [a, b]
    winners = [r for r in results if isinstance(r, LockAcquired)]
    losers = [r for r in results if r is None]
    assert len(winners) == 1
    assert len(losers) == 1
