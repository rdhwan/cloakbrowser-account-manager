import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { ExternalLink, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

import { AccountsService, ProfilesService } from "@/client";
import type { CloakProfileUpdate } from "@/client/types.gen";
import { StatusBadge } from "@/components/Common/StatusBadge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useBrowserStatus } from "@/hooks/useBrowser";

export const Route = createFileRoute(
  "/_layout/sites/$siteId/accounts/$accountId/",
)({
  component: AccountDetailPage,
  head: () => ({ meta: [{ title: "Account" }] }),
});

// function Breadcrumb({
//   siteId,
//   siteName,
//   accountLabel,
// }: {
//   siteId: string;
//   siteName: string;
//   accountLabel: string;
// }) {
//   return (
//     <nav className="flex items-center gap-1.5 text-sm text-muted-foreground mb-2">
//       <Link to="/sites" className="hover:text-foreground transition-colors">
//         Sites
//       </Link>
//       <span>/</span>
//       <Link
//         to="/sites/$siteId"
//         params={{ siteId }}
//         className="hover:text-foreground transition-colors"
//       >
//         {siteName}
//       </Link>
//       <span>/</span>
//       <span>Accounts</span>
//       <span>/</span>
//       <span className="text-foreground">{accountLabel}</span>
//     </nav>
//   );
// }

const RESOLUTION_PRESETS: { label: string; w: number; h: number }[] = [
  { label: "1920x1080 — Full HD", w: 1920, h: 1080 },
  { label: "2560x1440 — QHD", w: 2560, h: 1440 },
  { label: "1366x768 — HD", w: 1366, h: 768 },
  { label: "1440x900", w: 1440, h: 900 },
  { label: "1536x864", w: 1536, h: 864 },
  { label: "1280x720 — 720p", w: 1280, h: 720 },
];

const GPU_PRESETS: { label: string; vendor: string; renderer: string }[] = [
  {
    label: "NVIDIA RTX 3070",
    vendor: "Google Inc. (NVIDIA)",
    renderer:
      "ANGLE (NVIDIA, NVIDIA GeForce RTX 3070 (0x00002484) Direct3D11 vs_5_0 ps_5_0, D3D11)",
  },
  {
    label: "NVIDIA RTX 4070",
    vendor: "Google Inc. (NVIDIA)",
    renderer:
      "ANGLE (NVIDIA, NVIDIA GeForce RTX 4070 (0x00002786) Direct3D11 vs_5_0 ps_5_0, D3D11)",
  },
  {
    label: "AMD RX 6800 XT",
    vendor: "Google Inc. (AMD)",
    renderer:
      "ANGLE (AMD, AMD Radeon RX 6800 XT (0x000073BF) Direct3D11 vs_5_0 ps_5_0, D3D11)",
  },
  {
    label: "Intel UHD 770",
    vendor: "Google Inc. (Intel)",
    renderer:
      "ANGLE (Intel, Intel(R) UHD Graphics 770 (0x00004680) Direct3D11 vs_5_0 ps_5_0, D3D11)",
  },
  {
    label: "Apple M3 (macOS)",
    vendor: "Google Inc. (Apple)",
    renderer:
      "ANGLE (Apple, ANGLE Metal Renderer: Apple M3, Unspecified Version)",
  },
];

function SectionHeading({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mt-4 mb-2">
      {children}
    </p>
  );
}

function resolveResolutionPreset(
  w: number | null | undefined,
  h: number | null | undefined,
): string {
  const match = RESOLUTION_PRESETS.find((p) => p.w === w && p.h === h);
  return match ? match.label : "custom";
}

function ProfileForm({ accountId }: { accountId: string }) {
  const queryClient = useQueryClient();

  const { data: profile } = useQuery({
    queryKey: ["profile", accountId],
    queryFn: () =>
      ProfilesService.getProfileRoute({
        accountId,
      }),
  });

  const mutation = useMutation({
    mutationFn: (data: CloakProfileUpdate) =>
      ProfilesService.patchProfileRoute({
        accountId,
        requestBody: data,
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["profile", accountId] }),
  });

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
    fingerprint_seed: null,
    hardware_concurrency: null,
    gpu_vendor: null,
    gpu_renderer: null,
    geoip: false,
    clipboard_sync: false,
    launch_args: [],
    user_data_dir: null,
  });

  const [resolutionPreset, setResolutionPreset] = useState(
    "1920×1080 — Full HD",
  );
  const [gpuPreset, setGpuPreset] = useState("");
  const [launchArgInput, setLaunchArgInput] = useState("");

  // sync fetched profile into form state
  useEffect(() => {
    if (!profile) return;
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
      fingerprint_seed: profile.fingerprint_seed ?? null,
      hardware_concurrency: profile.hardware_concurrency ?? null,
      gpu_vendor: profile.gpu_vendor ?? null,
      gpu_renderer: profile.gpu_renderer ?? null,
      geoip: profile.geoip ?? false,
      clipboard_sync: profile.clipboard_sync ?? false,
      launch_args: profile.launch_args ?? [],
      user_data_dir: profile.user_data_dir ?? null,
    });
    setResolutionPreset(
      resolveResolutionPreset(profile.screen_width, profile.screen_height),
    );
  }, [profile]);

  const set = <K extends keyof CloakProfileUpdate>(
    k: K,
    v: CloakProfileUpdate[K],
  ) => setForm((f) => ({ ...f, [k]: v }));

  const addLaunchArg = () => {
    const trimmed = launchArgInput.trim();
    if (!trimmed) return;
    set("launch_args", [...(form.launch_args ?? []), trimmed]);
    setLaunchArgInput("");
  };

  const removeLaunchArg = (idx: number) =>
    set(
      "launch_args",
      (form.launch_args ?? []).filter((_, i) => i !== idx),
    );

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Browser Profile</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1 text-sm">
        {/* ── Identity ── */}
        <SectionHeading>Identity</SectionHeading>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="pf-name">Name</Label>
            <Input
              id="pf-name"
              value={form.name ?? ""}
              onChange={(e) => set("name", e.target.value)}
            />
          </div>

          <div className="space-y-1">
            <Label htmlFor="pf-seed">Fingerprint Seed</Label>
            <div className="flex gap-2">
              <Input
                id="pf-seed"
                value={form.fingerprint_seed ?? ""}
                placeholder="Leave blank to auto-generate"
                onChange={(e) =>
                  set("fingerprint_seed", e.target.value ? Number(e.target.value) : null)
                }
                className="font-mono text-xs"
              />
              <Button
                type="button"
                variant="outline"
                className="shrink-0"
                onClick={() => set("fingerprint_seed", Math.floor(Math.random() * 2 ** 31))}
              >
                Randomize
              </Button>
            </div>
          </div>
        </div>

        {/* ── Network ── */}
        <SectionHeading>Network</SectionHeading>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="pf-proxy">Proxy</Label>
            <Input
              id="pf-proxy"
              value={form.proxy ?? ""}
              placeholder="http://user:pass@host:port"
              onChange={(e) => set("proxy", e.target.value)}
            />
          </div>

          <div className="space-y-1">
            <Label htmlFor="pf-udd">User Data Dir</Label>
            <Input
              id="pf-udd"
              value={form.user_data_dir ?? ""}
              placeholder="/path/to/profile"
              onChange={(e) => set("user_data_dir", e.target.value || null)}
            />
          </div>
        </div>

        {/* ── Display ── */}
        <SectionHeading>Display</SectionHeading>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="pf-ua">User Agent</Label>
            <Input
              id="pf-ua"
              value={form.user_agent ?? ""}
              onChange={(e) => set("user_agent", e.target.value)}
            />
          </div>

          <div className="space-y-1">
            <Label htmlFor="pf-locale">Locale</Label>
            <Input
              id="pf-locale"
              value={form.locale ?? ""}
              placeholder="en-US"
              onChange={(e) => set("locale", e.target.value)}
            />
          </div>

          <div className="space-y-1">
            <Label htmlFor="pf-tz">Timezone</Label>
            <Input
              id="pf-tz"
              value={form.timezone ?? ""}
              placeholder="America/New_York"
              onChange={(e) => set("timezone", e.target.value)}
            />
          </div>

          <div className="space-y-1">
            <Label>Platform</Label>
            <Select
              value={form.platform ?? ""}
              onValueChange={(v) =>
                set(
                  "platform",
                  (v as CloakProfileUpdate["platform"]) || undefined,
                )
              }
            >
              <SelectTrigger>
                <SelectValue placeholder="Select platform" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="windows">Windows</SelectItem>
                <SelectItem value="macos">macOS</SelectItem>
                <SelectItem value="linux">Linux</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1">
            <Label>Color Scheme</Label>
            <Select
              value={form.color_scheme ?? ""}
              onValueChange={(v) =>
                set(
                  "color_scheme",
                  (v as CloakProfileUpdate["color_scheme"]) || undefined,
                )
              }
            >
              <SelectTrigger>
                <SelectValue placeholder="Select scheme" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="light">Light</SelectItem>
                <SelectItem value="dark">Dark</SelectItem>
                <SelectItem value="no_preference">No preference</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1 sm:col-span-2">
            <Label>Screen Resolution</Label>
            <Select
              value={resolutionPreset}
              onValueChange={(v) => {
                setResolutionPreset(v);
                const preset = RESOLUTION_PRESETS.find((p) => p.label === v);
                if (preset) {
                  set("screen_width", preset.w);
                  set("screen_height", preset.h);
                }
              }}
            >
              <SelectTrigger>
                <SelectValue placeholder="Select resolution" />
              </SelectTrigger>
              <SelectContent>
                {RESOLUTION_PRESETS.map((p) => (
                  <SelectItem key={p.label} value={p.label}>
                    {p.label}
                  </SelectItem>
                ))}
                <SelectItem value="custom">Custom</SelectItem>
              </SelectContent>
            </Select>
            {resolutionPreset === "custom" && (
              <div className="flex gap-2 mt-2">
                <Input
                  type="number"
                  placeholder="Width"
                  value={form.screen_width ?? ""}
                  onChange={(e) =>
                    set(
                      "screen_width",
                      e.target.value ? Number(e.target.value) : null,
                    )
                  }
                />
                <Input
                  type="number"
                  placeholder="Height"
                  value={form.screen_height ?? ""}
                  onChange={(e) =>
                    set(
                      "screen_height",
                      e.target.value ? Number(e.target.value) : null,
                    )
                  }
                />
              </div>
            )}
          </div>
        </div>

        {/* ── Hardware ── */}
        <SectionHeading>Hardware</SectionHeading>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="pf-hw-concurrency">CPU Threads</Label>
            <Input
              id="pf-hw-concurrency"
              type="number"
              placeholder="Auto (from seed)"
              value={form.hardware_concurrency ?? ""}
              onChange={(e) =>
                set(
                  "hardware_concurrency",
                  e.target.value ? Number(e.target.value) : null,
                )
              }
            />
          </div>

          <div className="space-y-1">
            <Label>GPU Preset</Label>
            <Select
              value={gpuPreset}
              onValueChange={(v) => {
                setGpuPreset(v);
                const preset = GPU_PRESETS.find((p) => p.label === v);
                if (preset) {
                  set("gpu_vendor", preset.vendor);
                  set("gpu_renderer", preset.renderer);
                }
              }}
            >
              <SelectTrigger>
                <SelectValue placeholder="Apply GPU preset…" />
              </SelectTrigger>
              <SelectContent>
                {GPU_PRESETS.map((p) => (
                  <SelectItem key={p.label} value={p.label}>
                    {p.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1">
            <Label htmlFor="pf-gpu-vendor">GPU Vendor</Label>
            <Input
              id="pf-gpu-vendor"
              value={form.gpu_vendor ?? ""}
              placeholder="Auto (from seed)"
              onChange={(e) => set("gpu_vendor", e.target.value || null)}
            />
          </div>

          <div className="space-y-1">
            <Label htmlFor="pf-gpu-renderer">GPU Renderer</Label>
            <Input
              id="pf-gpu-renderer"
              value={form.gpu_renderer ?? ""}
              placeholder="Auto (from seed)"
              onChange={(e) => set("gpu_renderer", e.target.value || null)}
              className="font-mono text-xs"
            />
          </div>
        </div>

        {/* ── Behavior ── */}
        <SectionHeading>Behavior</SectionHeading>
        <div className="flex flex-wrap gap-6 pt-1">
          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.humanize}
              onCheckedChange={(v) => set("humanize", !!v)}
            />
            <span>Humanize</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.headless}
              onCheckedChange={(v) => set("headless", !!v)}
            />
            <span>Headless</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.auto_launch}
              onCheckedChange={(v) => set("auto_launch", !!v)}
            />
            <span>Auto Launch</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.geoip}
              onCheckedChange={(v) => set("geoip", !!v)}
            />
            <span>GeoIP</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <Checkbox
              checked={!!form.clipboard_sync}
              onCheckedChange={(v) => set("clipboard_sync", !!v)}
            />
            <span>Clipboard Sync</span>
          </label>
        </div>

        {form.humanize && (
          <div className="space-y-1 max-w-xs mt-3">
            <Label>Human Preset</Label>
            <Select
              value={form.human_preset ?? ""}
              onValueChange={(v) =>
                set(
                  "human_preset",
                  (v as CloakProfileUpdate["human_preset"]) || undefined,
                )
              }
            >
              <SelectTrigger>
                <SelectValue placeholder="Select preset" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="default">Default</SelectItem>
                <SelectItem value="careful">Careful</SelectItem>
              </SelectContent>
            </Select>
          </div>
        )}

        {/* ── Advanced ── */}
        <SectionHeading>Advanced</SectionHeading>
        <div className="space-y-2">
          <Label>Launch Arguments</Label>
          <div className="flex gap-2">
            <Input
              value={launchArgInput}
              placeholder="--disable-extensions"
              onChange={(e) => setLaunchArgInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addLaunchArg();
                }
              }}
            />
            <Button
              type="button"
              variant="outline"
              className="shrink-0"
              onClick={addLaunchArg}
            >
              Add
            </Button>
          </div>
          {(form.launch_args ?? []).length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {(form.launch_args ?? []).map((arg, i) => (
                <span
                  key={i}
                  className="inline-flex items-center gap-1 rounded-md border bg-muted px-2 py-0.5 font-mono text-xs"
                >
                  {arg}
                  <button
                    type="button"
                    onClick={() => removeLaunchArg(i)}
                    className="ml-0.5 text-muted-foreground hover:text-foreground transition-colors"
                    aria-label={`Remove ${arg}`}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="pt-4">
          <Button
            onClick={() => mutation.mutate(form)}
            disabled={mutation.isPending}
          >
            {mutation.isPending ? "Saving…" : "Save Profile"}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function StatusSelect({
  siteId,
  accountId,
  status,
}: {
  siteId: string;
  accountId: string;
  status: string;
}) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: (newStatus: string) =>
      AccountsService.updateAccountRoute({
        siteId,
        accountId,
        requestBody: { status: newStatus as "active" | "suspended" | "banned" },
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ["account", siteId, accountId],
      }),
  });
  return (
    <Select
      value={status}
      onValueChange={(v) => mutation.mutate(v)}
      disabled={mutation.isPending}
    >
      <SelectTrigger className="w-32 h-8 text-xs">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="active">Active</SelectItem>
        <SelectItem value="suspended">Suspended</SelectItem>
        <SelectItem value="banned">Banned</SelectItem>
      </SelectContent>
    </Select>
  );
}

function DeleteAccountButton({
  siteId,
  accountId,
  accountLabel,
}: {
  siteId: string;
  accountId: string;
  accountLabel: string;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);

  const mutation = useMutation({
    mutationFn: () => AccountsService.deleteAccountRoute({ siteId, accountId }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["accounts", siteId] });
      navigate({ to: "/sites/$siteId", params: { siteId } });
    },
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="destructive" size="sm">
          <Trash2 className="mr-2 h-4 w-4" />
          Delete Account
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete account "{accountLabel}"?</DialogTitle>
          <DialogDescription className="space-y-2 pt-1">
            <span className="block">This will permanently delete:</span>
            <ul className="list-disc list-inside space-y-1 text-sm">
              <li>The account and all its data</li>
              <li>
                The browser profile and all saved cookies, sessions, and history
              </li>
              <li>The Chrome user data directory on disk</li>
            </ul>
            <span className="block pt-1 font-medium text-destructive">
              This action cannot be undone.
            </span>
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => setOpen(false)}
            disabled={mutation.isPending}
          >
            Cancel
          </Button>
          <Button
            variant="destructive"
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending}
          >
            {mutation.isPending ? "Deleting…" : "Delete permanently"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function AccountDetailPage() {
  const { siteId, accountId } = Route.useParams();

  const {
    data: account,
    isError,
    error,
  } = useQuery({
    queryKey: ["account", siteId, accountId],
    queryFn: () => AccountsService.getAccountRoute({ siteId, accountId }),
  });

  const { data: browserStatus } = useBrowserStatus(accountId);

  if (isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>
          {(error as Error)?.message ?? "Failed to load account."}
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      {/* <Breadcrumb
        siteId={siteId}
        siteName={site?.name ?? siteId}
        accountLabel={account?.label ?? accountId}
      /> */}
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
          <StatusSelect
            siteId={siteId}
            accountId={accountId}
            status={account?.status ?? "active"}
          />
          <Button asChild variant="outline">
            <Link
              to="/sites/$siteId/accounts/$accountId/browser"
              params={{ siteId, accountId }}
            >
              <ExternalLink className="mr-2 h-4 w-4" />
              Open Browser
            </Link>
          </Button>
          <DeleteAccountButton
            siteId={siteId}
            accountId={accountId}
            accountLabel={account?.label ?? accountId}
          />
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
                <span className="text-xs whitespace-pre-wrap">
                  {account.notes}
                </span>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium">
              Browser Status
            </CardTitle>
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
  );
}
