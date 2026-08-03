# Plan 07 — Frontend: Sites, Accounts, Profiles

## Goal

Replace Item boilerplate with Sites/Accounts/CloakProfile UI. Regenerate
client, wire TanStack Query hooks, build shadcn-based pages.

## Scope

Frontend only. Backend must be at plan 03 state minimum.

## Steps

### 1. Regenerate client

```bash
bash scripts/generate-client.sh
```

Verify `frontend/src/client/` has `sites`, `accounts`, `profiles` SDK modules.

### 2. Delete boilerplate

Remove `frontend/src/routes/_layout/items.tsx` (or equivalent Item pages).
Remove Item-related hooks.

### 3. TanStack Query hooks — `hooks/`

```typescript
// hooks/useSites.ts
export const useSites = () =>
  useQuery({ queryKey: ["sites"], queryFn: () => SitesService.getSites() })

export const useCreateSite = () =>
  useMutation({ mutationFn: SitesService.createSite, onSuccess: () => queryClient.invalidateQueries({ queryKey: ["sites"] }) })

// hooks/useAccounts.ts
export const useAccounts = (siteId: string) =>
  useQuery({ queryKey: ["accounts", siteId], queryFn: () => AccountsService.getAccountsBySite({ siteId }) })

// hooks/useProfile.ts
export const useProfile = (accountId: string) =>
  useQuery({ queryKey: ["profile", accountId], queryFn: () => ProfilesService.getProfile({ id: accountId }) })

export const useUpsertProfile = (accountId: string) =>
  useMutation({ mutationFn: (data) => ProfilesService.upsertProfile({ id: accountId, requestBody: data }) })
```

### 4. Pages — TanStack Router routes

File structure:
```
frontend/src/routes/_layout/
  sites/
    index.tsx          → site list
    $siteId/
      index.tsx        → site detail + account list
      accounts/
        new.tsx        → create account modal/page
        $accountId/
          index.tsx    → account detail + profile form
          browser.tsx  → VNC viewer (Plan 08)
```

#### `sites/index.tsx`

```tsx
// List: shadcn Table or Card grid
// Columns: name, url, account count, rotation enabled, actions
// "New Site" → Sheet (right drawer) with SiteForm
// Row click → navigate to $siteId
```

#### `sites/$siteId/index.tsx`

```tsx
// Header: site name + edit button
// Tabs: Accounts | Rotation Config | API Keys (Plan 08)
// Accounts tab: shadcn Table
//   columns: label, status badge, proxy masked, tags, actions (launch/stop/open)
//   "New Account" button → AccountForm Sheet
```

#### `SiteForm` + `AccountForm` — shadcn Sheet + react-hook-form

```tsx
// SiteForm fields: name, url, notes, rotation_enabled, max_concurrency, idle_timeout_seconds
// AccountForm fields: label, site_id, status, notes
// Both: zodResolver for validation, field errors inline
// ponytail: no custom form lib — react-hook-form already in project
```

#### `ProfileForm` (inside account detail)

```tsx
// Inline form on account detail page — not separate route
// Fields: proxy, timezone, user_agent, viewport (w×h), locale, webgl_vendor, webgl_renderer, auto_launch
// proxy field: masked display, "Edit" reveals input
// Tags: shadcn Badge list + add/remove inline
// Save → useUpsertProfile mutation
```

### 5. Status badge component

```tsx
// components/StatusBadge.tsx
const STATUS_COLORS = {
  active: "bg-green-100 text-green-800",
  inactive: "bg-gray-100 text-gray-700",
  banned: "bg-red-100 text-red-800",
  suspended: "bg-yellow-100 text-yellow-800",
}

export const StatusBadge = ({ status }: { status: AccountStatus }) => (
  <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium", STATUS_COLORS[status])}>
    {status}
  </span>
)
```

### 6. Navigation

Add "Sites" to sidebar nav in `components/ui/sidebar.tsx` (or equivalent).
Remove "Items" link.

### 7. Error + loading states

Every query: show `<Skeleton>` while loading, `<Alert variant="destructive">` on error.
Use shadcn `Skeleton` and `Alert` — no custom components.

## Verification

```bash
cd frontend
bun run build  # must pass with no TS errors
bun run dev    # visual check: /sites loads, site detail loads, profile form saves
```

## Commit

```bash
git add -A
git commit -m "feat(frontend): sites/accounts/profile pages, remove Item boilerplate"
```
