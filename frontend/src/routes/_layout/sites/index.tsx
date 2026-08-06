import { zodResolver } from "@hookform/resolvers/zod";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { Plus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { StatusBadge } from "@/components/Common/StatusBadge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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
import { LoadingButton } from "@/components/ui/loading-button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import useCustomToast from "@/hooks/useCustomToast";
import { useCreateSite, useSites } from "@/hooks/useSites";
import { handleError } from "@/utils";

export const Route = createFileRoute("/_layout/sites/")({
  component: SitesPage,
  head: () => ({ meta: [{ title: "Sites" }] }),
});

const formSchema = z.object({
  name: z.string().min(1, { message: "Name is required" }),
  url: z.string().url({ message: "Must be a valid URL" }),
  notes: z.string().optional(),
  rotation_enabled: z.boolean(),
  max_concurrency: z.number().int().min(1).max(100),
  idle_timeout_seconds: z.number().int().min(-1),
});
type FormData = z.infer<typeof formSchema>;

function NewSiteDialog() {
  const [open, setOpen] = useState(false);
  const { showSuccessToast, showErrorToast } = useCustomToast();
  const mutation = useCreateSite();
  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    defaultValues: {
      name: "",
      url: "",
      notes: "",
      rotation_enabled: false,
      max_concurrency: 5,
      idle_timeout_seconds: 300,
    },
  });

  const onSubmit = (data: FormData) =>
    mutation.mutate(data, {
      onSuccess: () => {
        showSuccessToast("Site created");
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
          New Site
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>New Site</DialogTitle>
          <DialogDescription>
            Add a site to manage accounts for.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
            <FormField
              control={form.control}
              name="name"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Name</FormLabel>
                  <FormControl>
                    <Input placeholder="Instagram" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="url"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>URL</FormLabel>
                  <FormControl>
                    <Input placeholder="https://instagram.com" {...field} />
                  </FormControl>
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
            <div className="grid grid-cols-2 gap-4">
              <FormField
                control={form.control}
                name="max_concurrency"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Max Concurrency</FormLabel>
                    <FormControl>
                      <Input
                        type="number"
                        min={1}
                        max={100}
                        {...field}
                        onChange={(e) => field.onChange(e.target.valueAsNumber)}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="idle_timeout_seconds"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Idle Timeout (s)</FormLabel>
                    <FormControl>
                      <Input
                        type="number"
                        min={0}
                        {...field}
                        onChange={(e) => field.onChange(e.target.valueAsNumber)}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>
            <FormField
              control={form.control}
              name="rotation_enabled"
              render={({ field }) => (
                <FormItem className="flex items-center gap-2 space-y-0">
                  <FormControl>
                    <Checkbox
                      checked={field.value}
                      onCheckedChange={field.onChange}
                    />
                  </FormControl>
                  <FormLabel className="cursor-pointer">
                    Enable rotation
                  </FormLabel>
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

function SitesPage() {
  const navigate = useNavigate();
  const { data: sites, isLoading, isError, error } = useSites();

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Sites</h1>
          <p className="text-muted-foreground">
            Manage sites and their accounts
          </p>
        </div>
        <NewSiteDialog />
      </div>

      {isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {(error as Error)?.message ?? "Failed to load sites."}
          </AlertDescription>
        </Alert>
      )}

      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Name</TableHead>
            <TableHead>URL</TableHead>
            <TableHead>Accounts</TableHead>
            <TableHead>Running</TableHead>
            <TableHead>Rotation</TableHead>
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
          {sites?.data.map((site) => (
            <TableRow
              key={site.id}
              className="cursor-pointer"
              onClick={() =>
                navigate({
                  to: "/sites/$siteId",
                  params: { siteId: site.id },
                })
              }
            >
              <TableCell className="font-medium">{site.name}</TableCell>
              <TableCell>
                <a
                  href={site.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-muted-foreground hover:text-foreground truncate max-w-48 block"
                  onClick={(e) => e.stopPropagation()}
                >
                  {site.url}
                </a>
              </TableCell>
              <TableCell className="tabular-nums">
                {site.account_count}
              </TableCell>
              <TableCell>
                <StatusBadge
                  status={(site.running_count ?? 0) > 0 ? "running" : "stopped"}
                  type="browser"
                />
              </TableCell>
              <TableCell>
                {site.rotation_enabled ? (
                  <StatusBadge status="active" />
                ) : (
                  <StatusBadge status="inactive" />
                )}
              </TableCell>
            </TableRow>
          ))}
          {!isLoading && !sites?.data.length && (
            <TableRow className="hover:bg-transparent">
              <TableCell
                colSpan={5}
                className="h-32 text-center text-muted-foreground"
              >
                No sites yet. Create one to get started.
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </div>
  );
}
