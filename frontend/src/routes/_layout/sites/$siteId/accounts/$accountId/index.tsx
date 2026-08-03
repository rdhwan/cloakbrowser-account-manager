import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { ExternalLink } from "lucide-react"
import { useState, useEffect } from "react"

import { AccountsService, SitesService, ProfilesService } from "@/client"
import type { CloakProfileUpdate } from "@/client/types.gen"
import { StatusBadge } from "@/components/Common/StatusBadge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { useBrowserStatus } from "@/hooks/useBrowser"

export const Route = createFileRoute(
  "/_layout/sites/$siteId/accounts/$accountId/",
)({
  component: AccountDetailPage,
  head: () => ({ meta: [{ title: "Account" }] }),
})

function Breadcrumb({ siteId, siteName, accountLabel }: { siteId: string; siteName: string; accountLabel: string }) {
  return (
    <nav className="flex items-center gap-1.5 text-sm text-muted-foreground mb-2">
      <Link to="/sites" className="hover:text-foreground transition-colors">Sites</Link>
      <span>/</span>
      <Link to="/sites/$siteId" params={{ siteId }} className="hover:text-foreground transition-colors">{siteName}</Link>
      <span>/</span>
      <span>Accounts</span>
      <span>/</span>
      <span className="text-foreground">{accountLabel}</span>
    </nav>
  )
}

function ProfileForm({ accountId }: { accountId: string }) {
  const queryClient = useQueryClient()

  const { data: profile } = useQuery({
    queryKey: ["profile", accountId],
    queryFn: () => ProfilesService.getProfile(accountId),
  })

  const mutation = useMutation({
    mutationFn: (data: CloakProfileUpdate) => ProfilesService.patchProfile(accountId, data),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["profile", accountId] }),
  })

  const [form, setForm] = useState<CloakProfileUpdate>({
    name: "",
    proxy: "",
    user_agent: "",
    locale: "",
    timezone: "",
    screen_width: 1920,
    screen_height: 1080,
    platform: undefined,
    humanize: false,
    human_preset: undefined,
    headless: false,
    auto_launch: false,
    color_scheme: undefined,
    fingerprint_seed: undefined,
    gpu_vendor: "",
    gpu_renderer: "",
    hardware_concurrency: undefined,
    geoip: true,
    clipboard_sync: true,
  })

  // sync fetched profile into form state
  useEffect(() => {
    if (!profile) return
    setForm({
      name: profile.name ?? "",
      proxy: profile.proxy ?? "",
      user_agent: profile.user_agent ?? "",
      locale: profile.locale ?? "",
      timezone: profile.timezone ?? "",
      screen_width: profile.screen_width ?? 1920,
      screen_height: profile.screen_height ?? 1080,
      platform: profile.platform ?? undefined,
      humanize: profile.humanize ?? false,
      human_preset: profile.human_preset ?? undefined,
      headless: profile.headless ?? false,
      auto_launch: profile.auto_launch ?? false,
      color_scheme: profile.color_scheme ?? undefined,
      fingerprint_seed: profile.fingerprint_seed ?? undefined,
      gpu_vendor: profile.gpu_vendor ?? "",
      gpu_renderer: profile.gpu_renderer ?? "",
      hardware_concurrency: profile.hardware_concurrency ?? undefined,
      geoip: profile.geoip ?? true,
      clipboard_sync: profile.clipboard_sync ?? true,
    })
  }, [profile])

  const set = <K extends keyof CloakProfileUpdate>(k: K, v: CloakProfileUpdate[K]) =>
    setForm(f => ({ ...f, [k]: v }))

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Browser Profile</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {/* name */}
          <div className="space-y-1">
            <Label htmlFor="pf-name">Name</Label>
            <Input id="pf-name" value={form.name ?? ""} onChange={e => set("name", e.target.value)} />
          </div>

          {/* proxy */}
          <div className="space-y-1">
            <Label htmlFor="pf-proxy">Proxy</Label>
            <Input id="pf-proxy" value={form.proxy ?? ""} placeholder="http://user:pass@host:port" onChange={e => set("proxy", e.target.value)} />
          </div>

          {/* user_agent */}
          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="pf-ua">User Agent</Label>
            <Input id="pf-ua" value={form.user_agent ?? ""} onChange={e => set("user_agent", e.target.value)} />
          </div>

          {/* locale */}
          <div className="space-y-1">
            <Label htmlFor="pf-locale">Locale</Label>
            <Input id="pf-locale" value={form.locale ?? ""} placeholder="en-US" onChange={e => set("locale", e.target.value)} />
          </div>

          {/* timezone */}
          <div className="space-y-1">
            <Label htmlFor="pf-tz">Timezone</Label>
            <Input id="pf-tz" value={form.timezone ?? ""} placeholder="America/New_York" onChange={e => set("timezone", e.target.value)} />
          </div>

          {/* screen */}
          <div className="space-y-1">
            <Label>Screen</Label>
            <div className="flex gap-2">
              <Input
                type="number"
                placeholder="Width"
                value={form.screen_width ?? 1920}
                onChange={e => set("screen_width", e.target.value ? Number(e.target.value) : null)}
              />
              <Input
                type="number"
                placeholder="Height"
                value={form.screen_height ?? 1080}
                onChange={e => set("screen_height", e.target.value ? Number(e.target.value) : null)}
              />
            </div>
          </div>

          {/* platform */}
          <div className="space-y-1">
            <Label>Platform</Label>
            <Select value={form.platform ?? ""} onValueChange={v => set("platform", v as CloakProfileUpdate["platform"] || undefined)}>
              <SelectTrigger><SelectValue placeholder="Select platform" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="windows">Windows</SelectItem>
                <SelectItem value="macos">macOS</SelectItem>
                <SelectItem value="linux">Linux</SelectItem>
              </SelectContent>
            </Select>
          </div>

          {/* color_scheme */}
          <div className="space-y-1">
            <Label>Color Scheme</Label>
            <Select value={form.color_scheme ?? ""} onValueChange={v => set("color_scheme", v as CloakProfileUpdate["color_scheme"] || undefined)}>
              <SelectTrigger><SelectValue placeholder="Select scheme" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="light">Light</SelectItem>
                <SelectItem value="dark">Dark</SelectItem>
                <SelectItem value="no-preference">No preference</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        {/* toggles */}
        <div className="flex flex-wrap gap-6 pt-1">
          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.humanize}
              onCheckedChange={v => set("humanize", !!v)}
            />
            <span>Humanize</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.headless}
              onCheckedChange={v => set("headless", !!v)}
            />
            <span>Headless</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.auto_launch}
              onCheckedChange={v => set("auto_launch", !!v)}
            />
            <span>Auto Launch</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.geoip}
              onCheckedChange={v => set("geoip", !!v)}
            />
            <span>GeoIP</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.clipboard_sync}
              onCheckedChange={v => set("clipboard_sync", !!v)}
            />
            <span>Clipboard Sync</span>
          </label>
        </div>

        {/* human_preset — only when humanize=true */}
        {form.humanize && (
          <div className="space-y-1 max-w-xs">
            <Label>Human Preset</Label>
            <Select value={form.human_preset ?? ""} onValueChange={v => set("human_preset", v as CloakProfileUpdate["human_preset"] || undefined)}>
              <SelectTrigger><SelectValue placeholder="Select preset" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="default">Default</SelectItem>
                <SelectItem value="careful">Careful</SelectItem>
              </SelectContent>
            </Select>
          </div>
        )}

        {/* fingerprint */}
        <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide pt-1">Fingerprint</p>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {/* fingerprint_seed */}
          <div className="space-y-1">
            <Label htmlFor="pf-fp-seed">Fingerprint Seed</Label>
            <Input
              id="pf-fp-seed"
              type="number"
              min={10000}
              max={99999}
              placeholder="Auto"
              value={form.fingerprint_seed ?? ""}
              onChange={e => set("fingerprint_seed", e.target.value || null)}
            />
          </div>

          {/* hardware_concurrency */}
          <div className="space-y-1">
            <Label htmlFor="pf-hw-conc">Hardware Concurrency</Label>
            <Input
              id="pf-hw-conc"
              type="number"
              min={1}
              max={64}
              placeholder="Auto"
              value={form.hardware_concurrency ?? ""}
              onChange={e => set("hardware_concurrency", e.target.value ? Number(e.target.value) : undefined)}
            />
          </div>

          {/* gpu_vendor */}
          <div className="space-y-1">
            <Label htmlFor="pf-gpu-vendor">GPU Vendor</Label>
            <Input
              id="pf-gpu-vendor"
              placeholder="e.g. Google Inc."
              value={form.gpu_vendor ?? ""}
              onChange={e => set("gpu_vendor", e.target.value)}
            />
          </div>

          {/* gpu_renderer */}
          <div className="space-y-1">
            <Label htmlFor="pf-gpu-renderer">GPU Renderer</Label>
            <Input
              id="pf-gpu-renderer"
              placeholder="e.g. ANGLE (Intel...)"
              value={form.gpu_renderer ?? ""}
              onChange={e => set("gpu_renderer", e.target.value)}
            />
          </div>
        </div>

        <Button
          onClick={() => mutation.mutate(form)}
          disabled={mutation.isPending}
        >
          {mutation.isPending ? "Saving…" : "Save Profile"}
        </Button>
      </CardContent>
    </Card>
  )
}

function AccountDetailPage() {
  const { siteId, accountId } = Route.useParams()

  const { data: account, isError, error } = useQuery({
    queryKey: ["account", siteId, accountId],
    queryFn: () => AccountsService.getAccount({ siteId, accountId }),
  })

  const { data: site } = useQuery({
    queryKey: ["site", siteId],
    queryFn: () => SitesService.getSite({ siteId }),
  })

  const { data: browserStatus } = useBrowserStatus(accountId)

  if (isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{(error as Error)?.message ?? "Failed to load account."}</AlertDescription>
      </Alert>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <Breadcrumb
        siteId={siteId}
        siteName={site?.name ?? siteId}
        accountLabel={account?.label ?? accountId}
      />
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            {account?.label ?? "Account"}
          </h1>
          <p className="text-muted-foreground text-sm">
            {account?.username ?? "No username"}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <StatusBadge status={account?.status ?? "active"} />
          <Button asChild variant="outline">
            <Link
              to="/sites/$siteId/accounts/$accountId/browser"
              params={{ siteId, accountId }}
            >
              <ExternalLink className="mr-2 h-4 w-4" />
              Open Browser
            </Link>
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium">Account Info</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Status</span>
              <StatusBadge status={account?.status ?? "active"} />
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Username</span>
              <span>{account?.username ?? "—"}</span>
            </div>
            {account?.notes && (
              <div className="flex flex-col gap-1">
                <span className="text-muted-foreground">Notes</span>
                <span className="text-xs whitespace-pre-wrap">{account.notes}</span>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium">Browser Status</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Status</span>
              <StatusBadge
                status={browserStatus?.status ?? "stopped"}
                type="browser"
              />
            </div>
            {browserStatus?.cdp_url && (
              <div className="flex justify-between gap-2">
                <span className="text-muted-foreground shrink-0">CDP URL</span>
                <span className="truncate font-mono text-xs">
                  {browserStatus.cdp_url}
                </span>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <ProfileForm accountId={accountId} />
    </div>
  )
}
