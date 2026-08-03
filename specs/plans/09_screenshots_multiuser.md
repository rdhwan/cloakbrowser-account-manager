# Plan 09 — Screenshots & Multi-User

## Goal

Screenshot capture endpoint per account. Multi-user isolation: accounts,
sites, profiles scoped strictly to owner. Superuser admin view.

## Scope

Backend only (screenshot endpoint + auth isolation audit).

## Steps

### 1. Screenshot endpoint

```python
# api/routes/browser.py (extend)

@router.get("/accounts/{id}/screenshot", response_class=Response)
async def screenshot(
    id: UUID,
    session: SessionDep,
    current_user: CurrentUser,
    bm: BrowserManagerDep,
):
    # 1. Verify account.owner_id == current_user.id (or superuser)
    # 2. state = bm.get_state(id) — raise 404 if not running
    # 3. Capture via CDP: Page.captureScreenshot
    # 4. Return Response(content=png_bytes, media_type="image/png")
    # ponytail: CDP screenshot beats Xvnc frame grab — no extra dep
```

CDP screenshot via existing `BrowserManager` context — no new dep needed:
```python
async def capture_screenshot(bm: BrowserManager, account_id: UUID) -> bytes:
    state = bm.get_state(account_id)  # raises 404 if not running
    context = state.context           # Playwright BrowserContext stored in RuntimeState (plan 04)
    page = context.pages[0]
    return await page.screenshot(type="png")
```

`ponytail: reuse existing context from RuntimeState — no connect/disconnect overhead, no extra dep`

Add `ScreenshotResponse` to models only if JSON wrapper needed — raw PNG preferred.

### 2. Screenshot in frontend

In account detail page (plan 07), add "Screenshot" button:
```tsx
// hooks/useBrowser.ts (extend)
export const useScreenshot = (accountId: string) =>
  useQuery({
    queryKey: ["screenshot", accountId],
    queryFn: async () => {
      const res = await fetch(`/api/v1/accounts/${accountId}/screenshot`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      })
      if (!res.ok) throw new Error("failed")
      const blob = await res.blob()
      return URL.createObjectURL(blob)
    },
    enabled: false, // manual trigger
  })
```

Button: "Screenshot" → `refetch()` → `<img src={data} />` in Dialog.
`ponytail: blob URL + dialog, no dedicated viewer page`

### 3. Multi-user isolation audit

Every query that touches `Site`, `Account`, `CloakProfile`, `ProfileTag`
must include owner filter. Audit checklist:

| Route | Filter |
|-------|--------|
| GET /sites | `where(Site.owner_id == user.id)` |
| GET /sites/{id} | verify `site.owner_id == user.id` |
| GET /accounts | via site ownership |
| GET /accounts/{id} | verify `account.site.owner_id == user.id` |
| GET /accounts/{id}/profile | verify via account |
| POST/PATCH any write | same pattern |

Helper: add `verify_site_owner(site_id, user_id, session)` and
`verify_account_owner(account_id, user_id, session)` in `crud.py`.
All routes call these — one place to fix, not every handler.
`ponytail: helper raises 404 (not 403) — avoids info leak on existence`

Browser routes: `bm.start/stop` only after ownership verified.

### 4. Superuser admin endpoints

Extend existing superuser pattern from `users.py` (already uses `is_superuser` guard):

```python
@router.get("/admin/accounts", response_model=AccountsPublic)
def admin_list_accounts(
    session: SessionDep,
    current_user: CurrentUser,
    owner_id: UUID | None = Query(default=None),
    skip: int = 0, limit: int = Query(default=100, le=1000),
):
    if not current_user.is_superuser:
        raise HTTPException(403)
    query = select(Account)
    if owner_id:
        query = query.where(Account.owner_id == owner_id)
    # return paginated
```

Same for `/admin/sites`, `/admin/browser-status` (all running browsers across users).

### 5. Rate limiting on screenshot + launch

Add simple in-process rate limit using `slowapi` or manual token bucket:
```python
# ponytail: dict[user_id → (count, window_start)] — no Redis needed for single-process
# screenshot: 10/min per user
# launch: 5/min per user
```

Add to `backend/pyproject.toml` only if token bucket is messier than slowapi.
Check if slowapi already present first.

### 6. Playwright dependency

Add to `backend/pyproject.toml`:
```toml
"playwright>=1.44.0,<2.0.0",
```

Post-install:
```bash
uv run playwright install chromium
```

Note in `README.md` (one line): Playwright browsers needed: `uv run playwright install chromium`.

## Verification

```bash
cd backend
uv run pytest app/tests/ -x -q
# smoke:
# GET /api/v1/accounts/{running_id}/screenshot → 200 image/png
# GET /api/v1/accounts/{other_user_id}/screenshot → 404
# GET /api/v1/admin/accounts (superuser) → 200
# GET /api/v1/admin/accounts (regular user) → 403
```

## Commit

```bash
git add -A
git commit -m "feat(screenshot): CDP screenshot endpoint, multi-user isolation, admin routes"
```
