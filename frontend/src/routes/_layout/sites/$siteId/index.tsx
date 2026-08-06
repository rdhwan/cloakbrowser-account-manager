import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Monitor, Plus, RefreshCw, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import type {
  AccountCreate,
  RotationAccountStatus,
  RotationResponse,
} from "@/client";
import { RotationService, SitesService } from "@/client";
import { StatusBadge } from "@/components/Common/StatusBadge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LoadingButton } from "@/components/ui/loading-button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAccounts, useCreateAccount } from "@/hooks/useAccounts";
import {
  useBrowserStatus,
  useLaunchBrowser,
  useStopBrowser,
} from "@/hooks/useBrowser";
import useCustomToast from "@/hooks/useCustomToast";
import { handleError } from "@/utils";

export const Route = createFileRoute("/_layout/sites/$siteId/")({
  component: SiteDetailPage,
  head: () => ({ meta: [{ title: "Site" }] }),
});

const accountFormSchema = z.object({
  label: z.string().min(1, { message: "Label is required" }),
  username: z.string().optional(),
  status: z.enum(["active", "suspended", "banned"]),
  notes: z.string().optional(),
});
type AccountFormData = z.infer<typeof accountFormSchema>;

function NewAccountDialog({ siteId }: { siteId: string }) {
  const [open, setOpen] = useState(false);
  const { showSuccessToast, showErrorToast } = useCustomToast();
  const mutation = useCreateAccount(siteId);
  const form = useForm<AccountFormData>({
    resolver: zodResolver(accountFormSchema),
    mode: "onBlur",
    defaultValues: { label: "", username: "", status: "active", notes: "" },
  });

  const onSubmit = (data: AccountFormData) =>
    mutation.mutate(data as AccountCreate, {
      onSuccess: () => {
        showSuccessToast("Account created");
        form.reset();
        setOpen(false);
      },
      onError: (err) => handleError.call(showErrorToast, err as any),
    });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="mr-2 h-4 w-4" />
          New Account
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>New Account</DialogTitle>
          <DialogDescription>Add an account to this site.</DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
            <FormField
              control={form.control}
              name="label"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Label</FormLabel>
                  <FormControl>
                    <Input placeholder="My account" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="username"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Username</FormLabel>
                  <FormControl>
                    <Input placeholder="@handle" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="status"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Status</FormLabel>
                  <Select
                    onValueChange={field.onChange}
                    defaultValue={field.value}
                  >
                    <FormControl>
                      <SelectTrigger className="w-full">
                        <SelectValue placeholder="Select status" />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      <SelectItem value="active">Active</SelectItem>
                      <SelectItem value="suspended">Suspended</SelectItem>
                      <SelectItem value="banned">Banned</SelectItem>
                    </SelectContent>
                  </Select>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="notes"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Notes</FormLabel>
                  <FormControl>
                    <textarea
                      className="border-input bg-background ring-offset-background placeholder:text-muted-foreground focus-visible:ring-ring flex min-h-[80px] w-full rounded-md border px-3 py-2 text-sm focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50"
                      placeholder="Optional notes..."
                      {...field}
                    />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancel
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Save
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  );
}

// ponytail: browser actions inline per row — avoids separate component file for two buttons
function BrowserActions({ accountId }: { accountId: string }) {
  const launch = useLaunchBrowser(accountId);
  const stop = useStopBrowser(accountId);
  const busy = launch.isPending || stop.isPending;
  return (
    <div className="flex justify-end gap-2">
      <Button
        variant="outline"
        size="sm"
        onClick={() => launch.mutate()}
        disabled={busy}
      >
        <Monitor className="mr-1 h-3.5 w-3.5" />
        Launch
      </Button>
      <Button
        variant="outline"
        size="sm"
        onClick={() => stop.mutate()}
        disabled={busy}
      >
        <Square className="mr-1 h-3.5 w-3.5" />
        Stop
      </Button>
    </div>
  );
}

function AccountBrowserBadge({ accountId }: { accountId: string }) {
  const { data } = useBrowserStatus(accountId);
  return <StatusBadge status={data?.status ?? "stopped"} type="browser" />;
}

function AccountsTab({ siteId }: { siteId: string }) {
  const navigate = useNavigate();
  const { data: accounts, isLoading } = useAccounts(siteId);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <NewAccountDialog siteId={siteId} />
      </div>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Label</TableHead>
            <TableHead>Username</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Browser</TableHead>
            <TableHead>
              <span className="sr-only">Actions</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {isLoading &&
            Array.from({ length: 4 }).map((_, i) => (
              <TableRow key={i}>
                {Array.from({ length: 5 }).map((_, j) => (
                  <TableCell key={j}>
                    <div className="h-4 w-24 animate-pulse rounded bg-muted" />
                  </TableCell>
                ))}
              </TableRow>
            ))}
          {accounts?.data.map((account) => (
            <TableRow key={account.id}>
              <TableCell
                className="font-medium cursor-pointer hover:underline"
                onClick={() =>
                  navigate({
                    to: "/sites/$siteId/accounts/$accountId",
                    params: { siteId, accountId: account.id },
                  })
                }
              >
                {account.label}
              </TableCell>
              <TableCell className="text-muted-foreground">
                {account.username ?? "—"}
              </TableCell>
              <TableCell>
                <StatusBadge status={account.status ?? "active"} />
              </TableCell>
              <TableCell>
                <AccountBrowserBadge accountId={account.id} />
              </TableCell>
              <TableCell>
                <BrowserActions accountId={account.id} />
              </TableCell>
            </TableRow>
          ))}
          {!isLoading && !accounts?.data.length && (
            <TableRow className="hover:bg-transparent">
              <TableCell
                colSpan={5}
                className="h-32 text-center text-muted-foreground"
              >
                No accounts yet.
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </div>
  );
}

function RotationTab({ siteId }: { siteId: string }) {
  const qc = useQueryClient();
  const { showSuccessToast, showErrorToast } = useCustomToast();

  const { data: rotationAccounts, isLoading } = useQuery({
    queryKey: ["rotation-accounts", siteId],
    queryFn: () => RotationService.rotationAccounts({ siteId }),
  });

  const rotateMutation = useMutation({
    mutationFn: () => RotationService.rotate({ siteId }),
    onSuccess: (data: RotationResponse) => {
      showSuccessToast(`Rotated to: ${data.label}`);
      qc.invalidateQueries({ queryKey: ["rotation-accounts", siteId] });
    },
    onError: (err) => handleError.call(showErrorToast, err as any),
  });

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <LoadingButton
          loading={rotateMutation.isPending}
          onClick={() => rotateMutation.mutate()}
        >
          <RefreshCw className="mr-2 h-4 w-4" />
          Rotate
        </LoadingButton>
      </div>

      {rotateMutation.data && (
        <div className="rounded-md border bg-muted/40 p-3 text-sm space-y-1">
          <p className="font-medium">Active: {rotateMutation.data.label}</p>
          <p className="font-mono text-xs text-muted-foreground truncate">
            {rotateMutation.data.cdp_url}
          </p>
        </div>
      )}

      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Label</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Browser</TableHead>
            <TableHead>CDP URL</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {isLoading &&
            Array.from({ length: 3 }).map((_, i) => (
              <TableRow key={i}>
                {Array.from({ length: 4 }).map((_, j) => (
                  <TableCell key={j}>
                    <div className="h-4 w-24 animate-pulse rounded bg-muted" />
                  </TableCell>
                ))}
              </TableRow>
            ))}
          {(rotationAccounts as RotationAccountStatus[] | undefined)?.map(
            (row) => (
              <TableRow key={row.account_id}>
                <TableCell className="font-medium">
                  <Link
                    to="/sites/$siteId/accounts/$accountId"
                    params={{ siteId, accountId: row.account_id }}
                    className="hover:underline"
                  >
                    {row.label}
                  </Link>
                </TableCell>
                <TableCell>
                  <StatusBadge status={row.status} />
                </TableCell>
                <TableCell>
                  <StatusBadge status={row.browser_status} type="browser" />
                </TableCell>
                <TableCell className="font-mono text-xs text-muted-foreground truncate max-w-[200px]">
                  {row.cdp_url ?? "—"}
                </TableCell>
              </TableRow>
            ),
          )}
          {!isLoading && !rotationAccounts?.length && (
            <TableRow className="hover:bg-transparent">
              <TableCell
                colSpan={4}
                className="h-32 text-center text-muted-foreground"
              >
                No rotation accounts.
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </div>
  );
}

function SettingsTab({ siteId }: { siteId: string }) {
  const { showSuccessToast, showErrorToast } = useCustomToast();
  const queryClient = useQueryClient();
  const { data: site } = useQuery({
    queryKey: ["site", siteId],
    queryFn: () => SitesService.getSiteRoute({ siteId }),
  });

  const [form, setForm] = useState({
    name: "",
    url: "",
    notes: "",
    icon_url: "",
    rotation_enabled: false,
    max_concurrency: 1,
    idle_timeout_seconds: 300,
  });

  useEffect(() => {
    if (!site) return;
    setForm({
      name: site.name ?? "",
      url: site.url ?? "",
      notes: site.notes ?? "",
      icon_url: site.icon_url ?? "",
      rotation_enabled: site.rotation_enabled ?? false,
      max_concurrency: site.max_concurrency ?? 1,
      idle_timeout_seconds: site.idle_timeout_seconds ?? 300,
    });
  }, [site]);

  const mutation = useMutation({
    mutationFn: () =>
      SitesService.updateSiteRoute({
        siteId,
        requestBody: {
          name: form.name,
          url: form.url,
          notes: form.notes || null,
          icon_url: form.icon_url || null,
          rotation_enabled: form.rotation_enabled,
          max_concurrency: form.max_concurrency,
          idle_timeout_seconds: form.idle_timeout_seconds,
        },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["site", siteId] });
      showSuccessToast("Site settings saved.");
    },
    onError: (err: unknown) => {
      showErrorToast((err as Error)?.message ?? "Failed to save settings.");
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Site Settings</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="settings-name">Name</Label>
          <Input
            id="settings-name"
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            required
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="settings-url">URL</Label>
          <Input
            id="settings-url"
            value={form.url}
            placeholder="https://example.com"
            onChange={(e) => setForm((f) => ({ ...f, url: e.target.value }))}
            required
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="settings-notes">Notes</Label>
          <textarea
            id="settings-notes"
            value={form.notes}
            onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))}
            className="flex min-h-[80px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="settings-icon-url">Icon URL</Label>
          <Input
            id="settings-icon-url"
            value={form.icon_url}
            placeholder="https://..."
            onChange={(e) =>
              setForm((f) => ({ ...f, icon_url: e.target.value }))
            }
          />
        </div>
        <div className="flex items-center gap-2">
          <Checkbox
            id="settings-rotation"
            checked={form.rotation_enabled}
            onCheckedChange={(checked) =>
              setForm((f) => ({ ...f, rotation_enabled: checked === true }))
            }
          />
          <Label htmlFor="settings-rotation">Enable rotation</Label>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="settings-max-concurrency">Max concurrency</Label>
          <Input
            id="settings-max-concurrency"
            type="number"
            min={1}
            value={form.max_concurrency}
            onChange={(e) =>
              setForm((f) => ({
                ...f,
                max_concurrency: Number(e.target.value),
              }))
            }
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="settings-idle-timeout">Idle timeout (seconds)</Label>
          <Input
            id="settings-idle-timeout"
            type="number"
            min={0}
            value={form.idle_timeout_seconds}
            onChange={(e) =>
              setForm((f) => ({
                ...f,
                idle_timeout_seconds: Number(e.target.value),
              }))
            }
          />
        </div>
        <Button
          onClick={() => mutation.mutate()}
          disabled={mutation.isPending}
          className="self-start"
        >
          {mutation.isPending ? "Saving…" : "Save settings"}
        </Button>
      </CardContent>
    </Card>
  );
}

function SiteDetailPage() {
  const { siteId } = Route.useParams();
  const {
    data: site,
    isError,
    error,
  } = useQuery({
    queryKey: ["site", siteId],
    queryFn: () => SitesService.getSiteRoute({ siteId }),
  });

  if (isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>
          {(error as Error)?.message ?? "Failed to load site."}
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">
          {site?.name ?? "Site"}
        </h1>
        <p className="text-muted-foreground text-sm">{site?.url}</p>
      </div>

      <Tabs defaultValue="accounts">
        <TabsList>
          <TabsTrigger value="accounts">Accounts</TabsTrigger>
          <TabsTrigger value="rotation">Rotation</TabsTrigger>
          <TabsTrigger value="settings">Settings</TabsTrigger>
        </TabsList>
        <TabsContent value="accounts" className="mt-4">
          <AccountsTab siteId={siteId} />
        </TabsContent>
        <TabsContent value="rotation" className="mt-4">
          <RotationTab siteId={siteId} />
        </TabsContent>
        <TabsContent value="settings" className="mt-4">
          <SettingsTab siteId={siteId} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
