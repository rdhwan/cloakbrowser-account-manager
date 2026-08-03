# Plan 08 — Frontend: VNC Viewer, Browser Controls, API Key Management

## Goal

VNC viewer page using noVNC. Browser launch/stop/status controls. API key
management UI. Rotation endpoint test panel.

## Scope

Frontend only. Backend must be at plan 05 state minimum.

## Steps

### 1. noVNC install

```bash
cd frontend
bun add @novnc/novnc
```

`@novnc/novnc` is the official npm-published noVNC library.
`ponytail: no custom RFB implementation — noVNC handles it`

### 2. `routes/_layout/sites/$siteId/accounts/$accountId/browser.tsx`

```tsx
import RFB from "@novnc/novnc/lib/rfb.js"
import { useEffect, useRef } from "react"
import { useParams } from "@tanstack/react-router"
import { useBrowserStatus, useLaunchBrowser, useStopBrowser } from "@/hooks/useBrowser"

export default function BrowserPage() {
  const { accountId } = useParams({ strict: false })
  const canvasRef = useRef<HTMLDivElement>(null)
  const rfbRef = useRef<RFB | null>(null)
  const { data: status } = useBrowserStatus(accountId)
  const launch = useLaunchBrowser(accountId)
  const stop = useStopBrowser(accountId)

  useEffect(() => {
    if (status?.status !== "running" || !canvasRef.current) return
    const token = localStorage.getItem("access_token")
    const ws = `ws://${location.host}/api/v1/accounts/${accountId}/vnc?token=${token}`
    rfbRef.current = new RFB(canvasRef.current, ws, { scaleViewport: true })
    return () => { rfbRef.current?.disconnect(); rfbRef.current = null }
  }, [status?.status, accountId])

  return (
    <div className="flex flex-col h-full gap-4 p-4">
      <div className="flex items-center gap-2">
        <BrowserStatusBadge status={status?.status} />
        {status?.status !== "running"
          ? <Button onClick={() => launch.mutate()} loading={launch.isPending}>Launch</Button>
          : <Button variant="destructive" onClick={() => stop.mutate()} loading={stop.isPending}>Stop</Button>
        }
      </div>
      {/* CDP info for copy */}
      {status?.cdp_url && (
        <CdpInfoPanel cdpUrl={status.cdp_url} cdpHttpUrl={status.cdp_http_url} />
      )}
      {/* VNC canvas */}
      <div ref={canvasRef} className="flex-1 rounded-lg border overflow-hidden bg-black" />
    </div>
  )
}
```

`BrowserStatusBadge` — extend `StatusBadge` from plan 07 with browser states:
`stopped`, `starting`, `running`, `error`.

`CdpInfoPanel` — simple card with copy-to-clipboard button for both URLs.
Use `navigator.clipboard.writeText()` — no extra lib.

### 3. `hooks/useBrowser.ts`

```typescript
export const useBrowserStatus = (accountId: string) =>
  useQuery({
    queryKey: ["browser", accountId],
    queryFn: () => BrowserService.getBrowserStatus({ id: accountId }),
    refetchInterval: (data) => data?.status === "starting" ? 1000 : 5000,
    // ponytail: poll interval instead of SSE — simple, sufficient for this use case
  })

export const useLaunchBrowser = (accountId: string) =>
  useMutation({
    mutationFn: () => BrowserService.launchBrowser({ id: accountId }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["browser", accountId] }),
  })

export const useStopBrowser = (accountId: string) =>
  useMutation({
    mutationFn: () => BrowserService.stopBrowser({ id: accountId }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["browser", accountId] }),
  })
```

Add "Open Browser" button/link on account row (plan 07 table) → navigates to
`/sites/$siteId/accounts/$accountId/browser`.

### 4. API Key management page

`routes/_layout/api-keys.tsx`

```tsx
// Table: name, prefix, scopes badge list, last_used_at, expires_at, active toggle, delete
// "New API Key" button → Dialog with form (name, scopes checkboxes, expires_at optional)
// On create: show full_key in Dialog once — "Copy this key now. It won't be shown again."
//   shadcn Alert variant="destructive" with copy button
// Delete: confirm Dialog before DELETE call
```

```typescript
// hooks/useApiKeys.ts
export const useApiKeys = () =>
  useQuery({ queryKey: ["api-keys"], queryFn: ApiKeysService.getApiKeys })

export const useCreateApiKey = () =>
  useMutation({
    mutationFn: ApiKeysService.createApiKey,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["api-keys"] }),
  })

export const useDeleteApiKey = () =>
  useMutation({
    mutationFn: (id: string) => ApiKeysService.deleteApiKey({ id }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["api-keys"] }),
  })
```

Add "API Keys" to sidebar nav.

### 5. Rotation test panel

On site detail page (plan 07), add "Rotation" tab:

```tsx
// RotationTab.tsx
// Shows: rotation enabled toggle (PATCH site), max_concurrency, idle_timeout_seconds
// "Test Rotate" button → GET /sites/{id}/rotate → show RotationResponse in Card
//   displays: account label, cdp_url (copy button), browser_status badge, idle_resets_at
// Account status table: all rotation accounts with live status
//   auto-refresh every 5s when any account is "starting"
```

`ponytail: same polling pattern as useBrowserStatus — no SSE needed here`

### 6. Navbar / global

Add breadcrumb nav in layout: Sites → [Site Name] → [Account] → Browser.
Use TanStack Router's `useMatch` or `useParams` to build breadcrumbs.
shadcn `Breadcrumb` component.

## Verification

```bash
cd frontend
npm run build  # no TS errors
npm run dev    # visual:
# /sites/{id}/accounts/{id}/browser → VNC canvas + launch/stop controls
# /api-keys → table, create dialog shows full key once
# /sites/{id} Rotation tab → test rotate shows response
```

## Commit

```bash
git add -A
git commit -m "feat(frontend): VNC viewer, browser controls, API key management, rotation panel"
```
