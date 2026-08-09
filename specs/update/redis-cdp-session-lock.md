# Redis-Backed CDP Session Lock

**Date:** 2026-08-09  
**Status:** Shipped

---

## Problem

Multiple Celery workers could race to acquire the same account's CDP session simultaneously, corrupting the browser profile mid-scrape. There was no distributed coordination — only an in-process threading lock that offers zero protection across worker processes.

---

## What Changed

### New: `app/services/cdp_lock.py`

Framework-agnostic lock service. All Redis operations are here. Import and call directly — no FastAPI dependency.

```python
from app.services.cdp_lock import acquire_lock, release_lock, heartbeat_lock, lock_status
```

**Key scheme:** `cdp_lock:{account_id}` → `lock_id` string, TTL-expiring.

**Functions:**

| Function | Returns | Notes |
|---|---|---|
| `acquire_lock(account_id, lock_id=None, ttl_seconds=120)` | `LockAcquired \| None` | `None` = already locked |
| `release_lock(account_id, lock_id)` | `"released" \| "not_found" \| "forbidden"` | Lua atomic |
| `heartbeat_lock(account_id, lock_id, ttl_seconds=120)` | `"renewed" \| "not_found" \| "forbidden"` | Lua atomic |
| `lock_status(account_id)` | `(bool, datetime \| None)` | Read-only |

`LockAcquired` fields: `.lock_id: str`, `.expires_at: datetime`

All acquire/release/renew ops are **atomic** — release and heartbeat use Lua `EVAL` so there is no check-then-act race. Acquire uses `SET NX EX` (single command, already atomic).

`lock_id` ownership: only the holder of the correct `lock_id` can release or renew. A stale worker cannot accidentally drop a lock a faster worker already re-acquired.

---

### New: `app/api/routes/lock.py`

Four REST endpoints, all under `/api/v1/accounts/{account_id}/lock/`. Auth required (`ApiKeyOrUser`) on all.

#### `POST /accounts/{account_id}/lock/acquire`

```json
// request
{ "lock_id": "optional-caller-id", "ttl_seconds": 120 }

// 200 — acquired
{ "lock_id": "abc123", "expires_at": "2026-08-09T10:02:00Z" }

// 409 — already locked
{ "detail": "locked", "expires_at": "2026-08-09T10:01:45Z" }
```

`lock_id` is optional. Omit → server generates UUID4. Supply → lets workers reuse a known ID across retries without a round-trip.

#### `POST /accounts/{account_id}/lock/release`

```json
// request
{ "lock_id": "abc123" }

// 200
{ "released": true }
// 404 — no lock held
// 403 — lock exists but belongs to different caller (your lock expired and was re-acquired)
```

#### `POST /accounts/{account_id}/lock/heartbeat`

Keep lock alive for scrapes longer than the initial TTL. Call every `TTL/2`.

```json
// request
{ "lock_id": "abc123", "ttl_seconds": 120 }

// 200
{ "renewed": true }
// 404 / 403 — same as release
```

#### `GET /accounts/{account_id}/lock/status`

Read-only. No `lock_id` required.

```json
{ "locked": true, "expires_at": "2026-08-09T10:02:00Z" }
```

---

### Modified: `GET /sites/{site_id}/rotate`

**The rotation endpoint now atomically acquires the CDP lock before returning URLs.**

```
200 → { ...existing fields..., "lock_id": "abc123", "lock_expires_at": "2026-08-09T10:02:00Z" }
409 → "Account CDP session already locked by another caller"
```

**Callers must hold the `lock_id` from the 200 response** and use it to call `/heartbeat` (if scrape > 120s) and `/release` when done.

A 409 from `/rotate` means the account is busy — backoff and retry. Do not call `/rotate` again immediately.

---

## Caller Flow (Celery worker)

```
1. GET /sites/{site_id}/rotate
   → 200: save cdp_url, cdp_ws_url, lock_id, lock_expires_at
   → 409: wait + retry (implement your own backoff)

2. Start scrape using cdp_url / cdp_ws_url

3. Every ~60s (TTL/2): POST /accounts/{account_id}/lock/heartbeat
   body: { "lock_id": "...", "ttl_seconds": 120 }
   → 403 means your lock expired — scrape is unsafe, abort

4. Scrape done: POST /accounts/{account_id}/lock/release
   body: { "lock_id": "..." }
```

No separate acquire call needed — `/rotate` handles it atomically. A caller that got a 409 never receives a CDP URL.

---

## Configuration

Three new env vars (all have defaults, only `REDIS_URL` typically needs to be set):

| Var | Default | Description |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection string |
| `CDP_LOCK_TTL_SECONDS` | `120` | Default lock TTL in seconds |
| `CDP_LOCK_KEY_PREFIX` | `cdp_lock` | Redis key prefix |

The `.env` already has `REDIS_URL` set for local dev.

---

## New Dependencies

Added to `pyproject.toml`:

- `redis[asyncio]>=5.0.0,<6.0.0` (runtime)
- `fakeredis>=2.37.0` + `lupa>=2.8` (dev/test only)

---

## Tests

`tests/unit/test_cdp_lock.py` — 7 cases, 0 external deps at runtime (fakeredis patches Redis client):

| Test | Covers |
|---|---|
| `test_acquire_free` | Acquire on unlocked account → LockAcquired |
| `test_acquire_locked_409` | Second acquire on same account → None |
| `test_release_correct_id` | Release with correct lock_id → "released" |
| `test_release_wrong_id` | Release with wrong lock_id → "forbidden" |
| `test_release_nonexistent` | Release with no lock → "not_found" |
| `test_heartbeat_extends_ttl` | Heartbeat with longer TTL → expires_at extended |
| `test_concurrent_acquire_one_wins` | Concurrent asyncio.gather → exactly one wins |

Run: `pytest tests/unit/test_cdp_lock.py -v`

---

## What This Does Not Do

- **No server-side wait/queue.** Callers handle backoff themselves. `/rotate` returns 409 immediately if busy.
- **No cross-account locks.** Every `account_id` is independent.
- **No automatic release on worker death.** TTL handles cleanup — crashed workers strand the lock for at most `CDP_LOCK_TTL_SECONDS` (default 2 min).
