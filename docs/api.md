# CloakBrowser Account Manager — API Reference

All endpoints are under `/api/v1`. Base URL example: `http://localhost:8000/api/v1`.

---

## Authentication

Two methods are accepted interchangeably on supported endpoints:

| Method | Header |
|---|---|
| JWT Bearer | `Authorization: Bearer <jwt_token>` |
| API Key | `Authorization: Bearer cbm_<key>` |

Obtain a JWT via `POST /login/access-token`. Obtain an API key via the `/api-keys` endpoints (JWT required to create keys).

Endpoints marked **API Key supported** accept either method. All others require JWT only.

> API keys are prefixed with `cbm_` and hashed with SHA-256 at rest. The full key is returned **only at creation time** — store it securely.

---

## Browser Pool

### Get all accounts (pool) for a site

Lists all accounts belonging to a site, including live browser status.

```
GET /sites/{site_id}/accounts/
```

**Auth:** JWT only

**Path params:**
| Param | Type | Description |
|---|---|---|
| `site_id` | UUID | Site identifier |

**Response `200`:**
```json
{
  "data": [
    {
      "id": "uuid",
      "site_id": "uuid",
      "label": "Account A",
      "username": "user@example.com",
      "status": "active",
      "is_running": true,
      "created_at": "2026-01-01T00:00:00Z"
    }
  ],
  "count": 1
}
```

`is_running` reflects live browser state at query time.

`status` enum: `active` | `suspended` | `banned` | `pending`

---

## Browser Lifecycle

### Launch browser

Starts the Cloak browser for a single account.

```
POST /accounts/{account_id}/browser/launch
```

**Auth:** JWT only

**Path params:**
| Param | Type | Description |
|---|---|---|
| `account_id` | UUID | Account identifier |

**Response `200` — `BrowserStatusResponse`:**
```json
{
  "account_id": "uuid",
  "status": "running",
  "cdp_port": 9222,
  "cdp_url": "/api/v1/accounts/{account_id}/cdp/ws",
  "cdp_http_url": "/api/v1/accounts/{account_id}/cdp/json"
}
```

`status` enum: `running` | `stopped` | `error`

**Errors:**
| Code | Reason |
|---|---|
| 404 | Account not found |
| 409 | Browser already running |

---

### Get browser status

```
GET /accounts/{account_id}/browser/status
```

**Auth:** JWT only

**Response `200` — `BrowserStatusResponse`:** same shape as launch response.

---

### Stop browser

```
DELETE /accounts/{account_id}/browser/stop
```

**Auth:** JWT only

**Response `200`:**
```json
{ "message": "Browser stopped" }
```

---

### Launch all browsers for a site

Starts browsers for every active account in a site concurrently.

```
POST /sites/{site_id}/browser/launch-all
```

**Auth:** JWT only

**Response `200` — array of `RotationAccountStatus`:**
```json
[
  {
    "account_id": "uuid",
    "label": "Account A",
    "status": "active",
    "browser_status": "running",
    "cdp_url": "/api/v1/accounts/{account_id}/cdp/ws"
  }
]
```

---

### Stop all browsers for a site

Stops all running browsers for a site.

```
DELETE /sites/{site_id}/browser/stop-all
```

**Auth:** JWT only

**Response `200`:**
```json
{ "message": "Stopped 3 accounts" }
```

---

## Browser Rotation

### Rotate — get next account

Returns the next account in the round-robin rotation. Starts its browser if not already running. This is the primary endpoint for automation clients.

```
GET /sites/{site_id}/rotate
```

**Auth:** JWT **or API Key** ✓

**Path params:**
| Param | Type | Description |
|---|---|---|
| `site_id` | UUID | Site identifier |

**Query params:**
| Param | Type | Default | Description |
|---|---|---|---|
| `wait_seconds` | int (0–30) | `0` | If >0, retry the round-robin ring until a lock is acquired or the deadline passes. `0` = single attempt, return immediately. |

On success, the response includes a CDP session lock (`lock_id`, `lock_expires_at`, default TTL 120s). Renew it via `POST /accounts/{account_id}/lock/heartbeat`; release it via `POST /accounts/{account_id}/lock/release`.

**Response `200` — `RotationResponse`:**
```json
{
  "account_id": "uuid",
  "label": "Account A",
  "cdp_url": "/api/v1/accounts/{account_id}/cdp/ws",
  "cdp_ws_url": "ws://host/api/v1/accounts/{account_id}/cdp/ws?token=...",
  "cdp_http_url": "/api/v1/accounts/{account_id}/cdp/json",
  "browser_status": "running",
  "idle_timeout_seconds": 300,
  "idle_resets_at": "2026-01-01T00:05:00Z",
  "lock_id": "uuid",
  "lock_expires_at": "2026-01-01T00:02:00Z"
}
```

`idle_resets_at` is `null` when `idle_timeout_seconds` is `0`.

**Errors:**
| Code | Reason |
|---|---|
| 400 | `rotation_enabled` is `false` on the site |
| 404 | Site not found or no active accounts |
| 409 | Picked account already locked (`wait_seconds=0`), or no account became available within `wait_seconds` |
| 429 | `max_concurrency` limit reached |

**Blocking behavior (`wait_seconds > 0`):** the server retries the ring every ~0.5s until a lock is acquired or the deadline passes. On timeout it returns `409`. `404`, `400`, and `429` are surfaced immediately (not retried) since they are configuration or hard-capacity states, not transient contention.

---

### Rotate proxy for an account

Swaps the proxy on an account's profile and restarts the browser with the new proxy.

```
POST /accounts/{account_id}/browser/rotate
```

**Auth:** JWT only

**Request body:**
```json
{
  "proxy": "http://user:pass@host:port"
}
```

**Response `200` — `RotationResponse`:** same shape as `/rotate`.

**Errors:**
| Code | Reason |
|---|---|
| 404 | Account not found |

---

### Get rotation account statuses

Returns browser status for every account in a site. Useful for monitoring the pool.

```
GET /sites/{site_id}/rotation/accounts
```

**Auth:** JWT only

**Response `200` — array of `RotationAccountStatus`:**
```json
[
  {
    "account_id": "uuid",
    "label": "Account A",
    "status": "active",
    "browser_status": "running",
    "cdp_url": "/api/v1/accounts/{account_id}/cdp/ws"
  }
]
```

`cdp_url` is `null` when browser is not running.

---

### Get rotation availability

Returns lock-availability counts for the site's active accounts. Intended for monitoring/alerting (e.g. "pool saturated >10 min"). It is a non-atomic snapshot — do **not** use it for dispatch gating; `rotate` remains the only atomic check.

```
GET /sites/{site_id}/rotation/available
```

**Auth:** JWT **or API Key** ✓

**Response `200` — `RotationAvailability`:**
```json
{ "total": 5, "locked": 3, "available": 2 }
```

`total` counts only `active` accounts (suspended/banned excluded).

---

### Update rotation config

Patches rotation settings for a site.

```
PATCH /sites/{site_id}/rotation/config
```

**Auth:** JWT only

**Request body** (all fields optional):
```json
{
  "rotation_enabled": true,
  "max_concurrency": 3,
  "idle_timeout_seconds": 300
}
```

`idle_timeout_seconds: 0` disables idle timeout.

**Response `200` — `SitePublic`:** updated site object.

---

## Account Status

### Update a single account

```
PATCH /sites/{site_id}/accounts/{account_id}
```

**Auth:** JWT only

**Request body** (all fields optional):
```json
{
  "label": "New label",
  "username": "new@example.com",
  "status": "suspended"
}
```

`status` enum: `active` | `suspended` | `banned` | `pending`

**Response `200` — `AccountPublic`**

---

### Bulk update account status

Mark multiple accounts with a new status in one call.

```
POST /sites/{site_id}/accounts/bulk-status
```

**Auth:** JWT only

**Request body:**
```json
{
  "account_ids": ["uuid-1", "uuid-2"],
  "status": "suspended"
}
```

**Response `200`:**
```json
{ "message": "Updated 2 accounts" }
```

---

## CDP (Chrome DevTools Protocol)

Used to connect automation tools (Playwright, Puppeteer, etc.) to a running browser.

### Get CDP connection info

```
GET /accounts/{account_id}/cdp
```

**Auth:** JWT only

**Response `200` — `CdpInfoResponse`:**
```json
{
  "account_id": "uuid",
  "cdp_url": "/api/v1/accounts/{account_id}/cdp/ws",
  "cdp_http_url": "/api/v1/accounts/{account_id}/cdp/json",
  "browser_status": "running",
  "usage_hint": "Use CDP over HTTP; WebSocket passthrough not available"
}
```

`cdp_url` and `cdp_http_url` are `null` when the browser is not running.

---

### CDP JSON — list targets

Proxies `/json` from the browser's CDP endpoint. Returns open pages/targets.

```
GET /accounts/{account_id}/cdp/json
```

**Auth:** JWT only

**Response `200`:** raw CDP targets JSON array from Chrome.

---

### CDP JSON — browser version

```
GET /accounts/{account_id}/cdp/json/version
```

**Auth:** JWT only

**Response `200`:** raw CDP version JSON. `webSocketDebuggerUrl` is rewritten to the proxied path.

**Errors:**
| Code | Reason |
|---|---|
| 409 | Browser not running |

---

### CDP WebSocket proxy

Bidirectional WebSocket proxy to a specific CDP page target. Use this with Playwright's `connect_over_cdp` or Puppeteer's `puppeteer.connect`.

```
WS /accounts/{account_id}/cdp/ws/{page_id}
```

**Auth:** JWT Bearer token via `?token=<jwt>` query param or `access_token` cookie. API keys (`cbm_...`) are also accepted via the same `?token=` param.

**Path params:**
| Param | Type | Description |
|---|---|---|
| `account_id` | UUID | Account identifier |
| `page_id` | string | Page target ID from `/cdp/json` (e.g. `devtools/page/ABC123`) |

**Close codes:**
| Code | Reason |
|---|---|
| 4401 | Unauthorized |
| 4404 | Account not found |
| 4409 | Browser not running |

**Usage example (Playwright):**
```python
cdp_info = requests.get(
    f"{BASE}/api/v1/accounts/{account_id}/cdp",
    headers={"Authorization": f"Bearer {api_key}"}
).json()

# get page_id from cdp/json, then:
browser = await playwright.chromium.connect_over_cdp(
    f"{WS_BASE}/api/v1/accounts/{account_id}/cdp/ws/{page_id}?token={api_key}"
)
```

---

## Screenshots

Take a PNG screenshot of a running browser via CDP.

```
GET /accounts/{account_id}/screenshot
```

**Auth:** JWT only

**Response `200`:** `image/png` binary

**Errors:**
| Code | Reason |
|---|---|
| 404 | Account not found |
| 409 | Browser not running |
| 500 | Screenshot capture failed |

---

## API Keys

### List API keys

```
GET /api-keys/
```

**Auth:** JWT only

**Response `200`:**
```json
{
  "data": [
    {
      "id": "uuid",
      "name": "My automation key",
      "prefix": "cbm_abc1",
      "scopes": [],
      "created_at": "2026-01-01T00:00:00Z",
      "last_used_at": "2026-01-01T00:00:00Z"
    }
  ],
  "count": 1
}
```

---

### Create API key

```
POST /api-keys/
```

**Auth:** JWT only

**Request body:**
```json
{
  "name": "My automation key",
  "scopes": []
}
```

**Response `201` — `ApiKeyCreated`:**
```json
{
  "id": "uuid",
  "name": "My automation key",
  "prefix": "cbm_abc1",
  "scopes": [],
  "created_at": "2026-01-01T00:00:00Z",
  "last_used_at": null,
  "full_key": "cbm_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
}
```

> `full_key` is returned **once only**. Store it immediately.

---

### Delete API key

```
DELETE /api-keys/{key_id}
```

**Auth:** JWT only

**Response `200`:**
```json
{ "message": "API key deleted" }
```

---

## Common Error Shape

All errors follow FastAPI's default structure:

```json
{
  "detail": "Error description"
}
```

---

## Quick Reference

| Endpoint | Method | Auth | Purpose |
|---|---|---|---|
| `/sites/{site_id}/accounts/` | GET | JWT | Pool: list all accounts + browser status |
| `/sites/{site_id}/rotate` | GET | JWT / **API Key** | Rotation: get next account, auto-start browser. `?wait_seconds=N` to block up to Ns |
| `/sites/{site_id}/rotation/accounts` | GET | JWT | Rotation: status of all accounts |
| `/sites/{site_id}/rotation/available` | GET | JWT / **API Key** | Rotation: availability counts `{total, locked, free}` |
| `/sites/{site_id}/rotation/config` | PATCH | JWT | Rotation: update config |
| `/accounts/{account_id}/browser/launch` | POST | JWT | Start browser |
| `/accounts/{account_id}/browser/status` | GET | JWT | Browser status |
| `/accounts/{account_id}/browser/stop` | DELETE | JWT | Stop browser |
| `/accounts/{account_id}/browser/rotate` | POST | JWT | Swap proxy + restart |
| `/sites/{site_id}/browser/launch-all` | POST | JWT | Start all browsers in site |
| `/sites/{site_id}/browser/stop-all` | DELETE | JWT | Stop all browsers in site |
| `/accounts/{account_id}/cdp` | GET | JWT | CDP connection info |
| `/accounts/{account_id}/cdp/json` | GET | JWT | CDP targets list |
| `/accounts/{account_id}/cdp/json/version` | GET | JWT | CDP browser version |
| `/accounts/{account_id}/cdp/ws/{page_id}` | WS | JWT / API Key | CDP WebSocket proxy |
| `/accounts/{account_id}/screenshot` | GET | JWT | Screenshot (PNG) |
| `/sites/{site_id}/accounts/{account_id}` | PATCH | JWT | Update account / set status |
| `/sites/{site_id}/accounts/bulk-status` | POST | JWT | Bulk status update |
| `/api-keys/` | GET / POST | JWT | List / create API keys |
| `/api-keys/{key_id}` | DELETE | JWT | Delete API key |
