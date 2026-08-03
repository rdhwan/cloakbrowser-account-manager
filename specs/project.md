# CloakBrowser Account Manager — Project Spec

## Problem

Managing many social media accounts in CloakBrowser is tedious. Each account
needs a dedicated browser profile with a unique fingerprint, proxy, and
session. Doing this one-by-one doesn't scale for 10 Facebook + 10 Instagram +
10 TikTok accounts.

This app wraps CloakBrowser-Manager's full profile engine (launch, VNC, CDP,
fingerprint, clipboard) inside a site/account organizational layer. You define
sites (Facebook, TikTok, etc.), create accounts under them, and each account
gets a real isolated CloakBrowser instance — launchable, viewable live via
VNC, and automatable via CDP.

---

## Core Concepts

**Site** — a social media platform. One site has many accounts.

**Account** — one social media identity. Backed by exactly one CloakBrowser
profile. Belongs to one site.

**CloakProfile** — the full browser identity config: fingerprint, proxy,
cookies, launch args, VNC/CDP runtime state. 1:1 with Account.

**CloakBrowser-Manager (embedded engine)** — the battle-tested launch/VNC/CDP
engine from `examples/CloakBrowser-Manager`. We embed it as an internal
service and expose it through our API, not as a separate process.

---

## Data Model

### Site
| field | type | notes |
|---|---|---|
| id | UUID PK | |
| owner_id | UUID FK → User | |
| name | str | e.g. "Facebook" |
| url | str | e.g. "https://facebook.com" |
| icon_url | str? | favicon or logo |
| rotation_enabled | bool | default false |
| max_concurrency | int | max simultaneous browsers for this site, default 5 |
| idle_timeout_seconds | int | 0 = disabled, default 300 |
| created_at | datetime | |

### ApiKey
| field | type | notes |
|---|---|---|
| id | UUID PK | |
| owner_id | UUID FK → User | |
| name | str | e.g. "n8n-automation" |
| key_prefix | str | first 8 chars, shown in UI |
| key_hash | str | SHA-256 of full key, never stored raw |
| scopes | json | `["rotate", "cdp", "accounts:read"]` |
| last_used_at | datetime? | updated on each use |
| expires_at | datetime? | null = never |
| is_active | bool | default true |
| created_at | datetime | |

### Account
| field | type | notes |
|---|---|---|
| id | UUID PK | |
| site_id | UUID FK → Site | cascade delete |
| owner_id | UUID FK → User | |
| label | str | e.g. "fb-account-01" |
| username | str? | login email/handle |
| notes | str? | freeform |
| status | enum | `active`, `suspended`, `banned` |
| created_at | datetime | |
| updated_at | datetime | |

### CloakProfile (1:1 with Account)
All fields mirror the CloakBrowser-Manager `profiles` table exactly, extended
with our FK:

| field | type | notes |
|---|---|---|
| id | UUID PK | |
| account_id | UUID FK → Account | cascade delete, unique |
| name | str | auto-set from account label |
| fingerprint_seed | int? | random 10000-99999 if null |
| proxy | str? | `http://user:pass@host:port` or `host:port:user:pass` |
| timezone | str? | e.g. `America/New_York` |
| locale | str? | e.g. `en-US` |
| platform | enum | `windows` / `macos` / `linux`, default `windows` |
| user_agent | str? | |
| screen_width | int | default 1920 |
| screen_height | int | default 1080 |
| gpu_vendor | str? | e.g. `Google Inc. (NVIDIA)` |
| gpu_renderer | str? | e.g. `ANGLE (NVIDIA GeForce RTX 3070)` |
| hardware_concurrency | int? | e.g. 8 |
| humanize | bool | default true, human-like input behavior |
| human_preset | enum | `default` / `careful` |
| headless | bool | default false |
| geoip | bool | default true, auto-detect tz/locale from proxy IP |
| clipboard_sync | bool | default true |
| auto_launch | bool | default false |
| color_scheme | enum | `light` / `dark` / `no-preference` |
| launch_args | json | extra Chromium flags array |
| notes | str? | |
| user_data_dir | str? | path on disk, set on first launch |
| updated_at | datetime | |

### ProfileTag (many per CloakProfile)
| field | type | notes |
|---|---|---|
| profile_id | UUID FK → CloakProfile | cascade delete |
| tag | str | |
| color | str | hex or named |
| PK | (profile_id, tag) | |

---

## Features

### 1. Auth
Existing JWT user/password auth (already scaffolded). All data scoped to
`current_user`.

### 2. Site Management
- Create / edit / delete sites
- List sites with live account count + running count badges
- Site icon (auto-fetch favicon or manual upload)

### 3. Account Management
- Create accounts under a site
- Edit label, username, notes, status
- Delete (cascades to CloakProfile + kills running browser + cleans user_data_dir)
- List accounts per site: status indicator, running state, proxy, platform, tags
- Bulk status update

### 4. CloakProfile Config (full feature parity with CloakBrowser-Manager)
Per-account profile editor with:
- **Fingerprint**: seed (randomize button), platform, screen resolution
  (presets: 1920×1080, 2560×1440, 1440×900, 1366×768, 1280×800, 1024×768),
  GPU vendor/renderer (presets: RTX 3070, RTX 4070, RX 6800 XT, UHD 770,
  Apple M3), hardware concurrency
- **Identity**: user agent, timezone, locale, color scheme
- **Proxy**: host:port:user:pass or URL format, normalized on save; field
  masked by default, reveal on click
- **Behavior**: humanize toggle + preset, headless toggle, geoip toggle,
  auto_launch toggle, clipboard_sync toggle
- **Tags**: colored tags (8 preset colors)
- **Launch args**: freeform Chromium flag array
- **Notes**: freeform

### 5. Browser Launch / Stop
- One-click launch per account → spawns isolated CloakBrowser on own X display
- Stop running browser
- Status indicator: stopped / starting / running / error
- Session persistence: user_data_dir survives restarts
- Auto-launch on app boot for profiles with `auto_launch=true`
- Stale process cleanup on startup (orphan Xvnc/Chrome/xclip + Singleton locks)

### 6. VNC Viewer (in-browser live view)
- noVNC WebSocket client embedded in account detail page
- Connect/disconnect button, fullscreen mode
- RFB proxy with:
  - Encoding whitelist
  - PointerEvent rewrite (6→11 byte KasmVNC format)
  - KasmVNC BinaryClipboard (type 180) → standard ServerCutText (type 3)
  - Strip unsupported extension types (150/248/252/255)
  - CSWSH origin check

### 7. Clipboard Sync
- Host→VNC: intercept Ctrl+V in VNC viewer → push text via API → xclip
- VNC→host: 2s polling, read via Playwright CDP `window.__clipboardText`,
  fallback to xclip
- Max clipboard payload: 1 MB

### 8. CDP Automation API
Per-account CDP passthrough so Playwright/Puppeteer can connect to a running
profile from external scripts:
- Get CDP endpoint info (url + usage hint)
- Proxied `/json/version` and `/json/list` with WS URL rewriting
- Browser-level CDP WebSocket passthrough
- Page-level CDP WebSocket passthrough (`devtools/{path}`)

### 9. Account Rotation

Per-site CDP round-robin for automation scripts that need to spread load across
multiple accounts without managing session state themselves.

**Lifecycle (lazy + timeout):**
1. Caller hits rotation endpoint → server picks next `active` account (round-robin index stored in memory, resets on restart)
2. If that account's browser is already running → reuse it, reset its idle timer
3. If not running → launch it on-demand, start idle timer
4. After `idle_timeout_seconds` of no hits → stop browser automatically
5. `idle_timeout_seconds = 0` → timeout disabled, browser stays alive until manually stopped

**Site-level rotation config** (stored on `Site` model):
| field | type | notes |
|---|---|---|
| rotation_enabled | bool | default false |
| max_concurrency | int | max browsers running simultaneously for this site, default 5 |
| idle_timeout_seconds | int | 0 = disabled, default 300 (5 min) |

**Rotation endpoint behavior:**
- Only picks accounts with `status = active`
- If all active accounts are at `max_concurrency` cap → return 429 with retry hint
- Returns account info + CDP endpoint for the chosen account
- Optionally accepts `?account_id=` to pin a specific account (skips round-robin)

**API routes:**
```
# Account Rotation (API-key or JWT auth)
GET    /sites/{site_id}/rotate              pick next account, lazy-launch, return CDP info
GET    /sites/{site_id}/rotation/accounts   list all active accounts + their CDP status
PATCH  /sites/{site_id}/rotation/config     update rotation_enabled, max_concurrency, idle_timeout_seconds
```

**Response shape for `/rotate`:**
```json
{
  "account_id": "uuid",
  "label": "fb-account-03",
  "cdp_url": "ws://host/api/v1/accounts/{id}/cdp",
  "cdp_http_url": "http://host/api/v1/accounts/{id}/cdp/json",
  "browser_status": "running",
  "idle_timeout_seconds": 300,
  "idle_resets_at": "2026-08-02T12:05:00Z"
}
```

**Idle timer implementation:**
- In-memory `dict[account_id → asyncio.TimerHandle]`; reset on each hit, cancel on manual stop
- `ponytail: in-memory timer, fine for single-process; use Redis TTL if multi-process needed`

### 10. API Key Management

Machine-to-machine auth for automation scripts. Keys authenticate the same
`User` they belong to — scoped read-only for client endpoints, no management
access.

**ApiKey model:**
| field | type | notes |
|---|---|---|
| id | UUID PK | |
| owner_id | UUID FK → User | |
| name | str | human label, e.g. "n8n-automation" |
| key_prefix | str | first 8 chars, shown in UI for identification |
| key_hash | str | SHA-256 of full key, stored only — never raw |
| scopes | json | list: `["rotate", "cdp", "accounts:read"]` |
| last_used_at | datetime? | updated on each use |
| expires_at | datetime? | null = never |
| is_active | bool | default true |
| created_at | datetime | |

**Key generation:**
- Full key = `cbm_` + 40 random URL-safe chars (returned once at creation, never again)
- Stored as `key_hash = SHA-256(full_key)`, `key_prefix = full_key[:8]`

**Auth flow:**
- `Authorization: Bearer cbm_...` → server recognizes `cbm_` prefix, looks up by hash
- Falls back to JWT if prefix not present
- `/api/v1/status` stays unauthenticated

**Endpoints reachable with API key (read-only client scope):**
- `GET /sites/{id}` — site info
- `GET /sites/{site_id}/accounts` — account list
- `GET /accounts/{id}` — account detail (no raw proxy/cookies)
- `GET /accounts/{id}/status` — running status
- `GET /accounts/{id}/cdp` — CDP info
- `GET /sites/{site_id}/rotation/accounts` — rotation account list
- `GET /sites/{site_id}/rotate` — rotation endpoint
- CDP WebSocket proxies (`/accounts/{id}/cdp`, `/accounts/{id}/cdp/devtools/...`)

**Management routes (JWT only, not API key):**
- All POST/PATCH/DELETE on sites, accounts, profiles
- Launch/stop browser
- VNC WebSocket

**API key management routes (JWT only):**
```
GET    /api-keys               list my keys (prefix + metadata, never hash)
POST   /api-keys               create key → returns full key once
DELETE /api-keys/{id}          revoke key
PATCH  /api-keys/{id}          update name / expires_at / is_active
```

### 12. Dashboard
- Total sites, total accounts, accounts by status
- Currently running profiles count
- System info: CloakBrowser binary version
- Recently updated accounts

---

## API Routes

All under `/api/v1/`. Auth via JWT bearer. WebSocket routes authenticated via
cookie or `?token=` query param.

```
# System
GET    /status                              healthcheck (unauthenticated)

# Sites
GET    /sites
POST   /sites
GET    /sites/{id}
PATCH  /sites/{id}
DELETE /sites/{id}

# Accounts
GET    /sites/{site_id}/accounts
POST   /sites/{site_id}/accounts
GET    /accounts/{id}
PATCH  /accounts/{id}
DELETE /accounts/{id}
PATCH  /accounts/bulk-status

# CloakProfile
GET    /accounts/{id}/profile
PUT    /accounts/{id}/profile              upsert full config
PATCH  /accounts/{id}/profile              partial update

# Browser lifecycle
POST   /accounts/{id}/launch
POST   /accounts/{id}/stop
GET    /accounts/{id}/status

# Clipboard
GET    /accounts/{id}/clipboard
POST   /accounts/{id}/clipboard            body: {text}

# VNC (WebSocket)
WS     /accounts/{id}/vnc

# CDP
GET    /accounts/{id}/cdp                  info + usage
GET    /accounts/{id}/cdp/json/version
GET    /accounts/{id}/cdp/json/list
WS     /accounts/{id}/cdp                  browser-level
WS     /accounts/{id}/cdp/devtools/{path}  page-level
```

---

## Frontend Routes (TanStack Router)

```
/                           → redirect /sites
/sites                      → site list + dashboard stats
/sites/$siteId              → account list for site
/accounts/$accountId        → account detail: VNC viewer + status + CDP info
/accounts/$accountId/edit   → profile config form (all fingerprint fields)
```

---

## Architecture

```
┌─────────────────────────────────────────┐
│  React 19 Frontend                      │
│  TanStack Router + Query + shadcn/ui    │
│  noVNC viewer (WebSocket)               │
└────────────────┬────────────────────────┘
                 │ REST + WebSocket
┌────────────────▼────────────────────────┐
│  FastAPI Backend                        │
│  ├── Site / Account / CloakProfile CRUD │
│  ├── BrowserManager (from CB-Manager)   │  ← launch/stop/track CloakBrowser
│  ├── VncManager (from CB-Manager)       │  ← KasmVNC display allocation
│  ├── RFB proxy (VNC WebSocket)          │
│  ├── CDP proxy (WebSocket passthrough)  │
│  └── Clipboard relay (xclip + CDP)      │
└────────────────┬────────────────────────┘
                 │
┌────────────────▼────────────────────────┐
│  PostgreSQL (via SQLModel + Alembic)     │
│  + encrypted proxy_password field       │
└─────────────────────────────────────────┘

Per running account:
  - KasmVNC Xvnc process on display :100+N, WS port 6100+N
  - CloakBrowser on --remote-debugging-port 5100+N
  - Persistent user_data_dir at /data/profiles/{account_id}/
```

---

## Infrastructure & Services

| component | details |
|---|---|
| CloakBrowser | `cloakbrowser[geoip]>=0.3.31`, stealth Chromium, Playwright-launched |
| KasmVNC | 1.3.3, per-profile Xvnc on `:100+N`, WS port `6100+N`, `-SecurityTypes None` |
| noVNC | 1.4.0, browser VNC client |
| xclip | X11 clipboard push/read |
| Playwright | launch_persistent_context_async + CDP clipboard read |
| CDP ports | range 5100–5199 |
| display base | :100, one display per running profile |

---

## Tech Stack

| layer | choice |
|---|---|
| backend | FastAPI + SQLModel + PostgreSQL + Alembic |
| browser engine | CloakBrowser + Playwright (ported from examples/) |
| VNC | KasmVNC + noVNC (ported from examples/) |
| auth | JWT (existing) |
| frontend | React 19 + TanStack Router + TanStack Query |
| UI | shadcn/ui + Tailwind v4 |
| API client | hey-api openapi-ts (auto-generated) |
| forms | react-hook-form + zod |
| testing BE | pytest |
| testing FE | Playwright |
| containers | Docker Compose (existing) |

---

## Docker Readiness

App must be fully runnable via `docker compose up` with zero host dependencies.

- Single `Dockerfile` multi-stage build: React → Python, KasmVNC + CloakBrowser preloaded (mirrors `examples/` pattern)
- `compose.yml` services: `backend` (FastAPI + browser engine), `db` (Postgres), optional `traefik` reverse proxy
- `compose.override.yml` for local dev (hot reload, exposed ports)
- All runtime paths configurable via env vars (`DATA_DIR`, `DB_URL`, `SECRET_KEY`, etc.)
- `/data` volume for persistent profile user-data-dirs and SQLite fallback
- `entrypoint.sh`: stale Xvnc/Chrome lock cleanup before uvicorn start
- Health check on `/api/v1/status` (unauthenticated)
- Non-root user in container

---

## Memory Safety

Browser instances + VNC displays are the primary leak surface. All lifecycle
code must be written defensively:

**Per-account runtime state** (in-memory dict, keyed by `account_id`):
- Holds: PID, display number, CDP port, VNC port, asyncio `TimerHandle` for idle timeout
- Must be cleaned on: stop, delete, app shutdown, crash recovery at startup
- `ponytail: in-process dict is enough for single-worker; use Redis if multi-process needed`

**Process lifecycle rules:**
- `BrowserManager.stop()` always kills both Chrome + Xvnc, removes display slot
- On startup: scan `/tmp/.X{N}-lock` and `ps aux | grep cloakbrowser` to reap orphans from prior crashes
- Never leak a display number: display pool must be returned on every exit path (normal, exception, timeout)
- Context manager or `try/finally` around every subprocess.Popen call

**Idle timeout timer:**
- `asyncio.get_event_loop().call_later(timeout, stop_callback)` — store handle, cancel on reuse
- Cancel handle before reassigning: `handle.cancel(); handle = loop.call_later(...)`
- On account delete: cancel timer, stop browser, release display

**VNC WebSocket proxy:**
- `asyncio.wait_for()` on all RFB reads — never block indefinitely
- Both proxy coroutines (client↔vnc) must cancel the sibling on disconnect
- Guard against `ConnectionResetError`, `asyncio.IncompleteReadError` without crashing the server

**CDP WebSocket proxy:**
- Same pattern: paired coroutines, mutual cancellation on disconnect

**Clipboard polling:**
- `asyncio.wait_for(page.evaluate(...), timeout=2.0)` — never let a hung CDP call block the poll loop

**General:**
- No bare `except: pass` — log and re-raise or recover explicitly
- `httpx.AsyncClient` used with `async with` (not module-level singleton without lifecycle)
- DB sessions from context manager, never leaked

---

## Security Notes

- Proxy passwords encrypted at rest (Fernet via `cryptography`). List
  endpoints return masked string; full value only on explicit profile GET.
- Cookies stored encrypted at rest if imported.
- All data routes scoped to `current_user`.
- VNC WebSocket: CSWSH origin check, no RFB auth (internal only, access
  controlled at HTTP layer).
- CDP proxy: only accessible to authenticated users, WS URLs rewritten to
  hide internal ports.
- API key stored as SHA-256 hash only; full key returned once at creation.
- Container runs as non-root; `DATA_DIR` volume is the only writable mount.

---

## Implementation Order

1. Port `BrowserManager` + `VncManager` from `examples/` into `backend/app/`
2. Replace boilerplate `Item` model → `Site`, `Account`, `CloakProfile`, `ProfileTag` + Alembic migrations
3. CRUD + routes: Sites
4. CRUD + routes: Accounts
5. CRUD + routes: CloakProfile (upsert pattern)
6. Launch/stop/status routes (wires into BrowserManager)
7. VNC WebSocket proxy route (RFB proxy from examples/)
8. CDP proxy routes (WebSocket passthrough from examples/)
9. Clipboard routes
10. Regenerate frontend API client (`generate-client`)
11. Frontend: Site list + dashboard
12. Frontend: Account list per site
13. Frontend: Account detail (VNC viewer + status + CDP info)
14. Frontend: Profile config form (all fingerprint fields + presets)
15. Encryption for proxy_password field
16. Auto-launch on boot + stale process cleanup in startup event
