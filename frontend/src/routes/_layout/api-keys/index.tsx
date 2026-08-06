import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Copy, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { type ApiKeyCreate, ApiKeysService } from "@/client";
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
import { handleError } from "@/utils";

export const Route = createFileRoute("/_layout/api-keys/")({
  component: ApiKeysPage,
  head: () => ({ meta: [{ title: "API Keys" }] }),
});

const SCOPE_OPTIONS = [
  "read",
  "write",
  "browser:launch",
  "browser:stop",
  "rotation",
] as const;

const formSchema = z.object({
  name: z.string().min(1, { message: "Name is required" }),
  scopes: z.array(z.string()),
  expires_at: z.string().optional(),
});
type FormData = z.infer<typeof formSchema>;

function NewApiKeyDialog() {
  const [open, setOpen] = useState(false);
  // ponytail: full_key shown once — stored in local state, gone on close
  const [fullKey, setFullKey] = useState<string | null>(null);
  const { showSuccessToast, showErrorToast } = useCustomToast();
  const qc = useQueryClient();
  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    defaultValues: { name: "", scopes: [], expires_at: "" },
  });

  const mutation = useMutation({
    mutationFn: (data: ApiKeyCreate) =>
      ApiKeysService.createApiKeyRoute({ requestBody: data }),
    onSuccess: (data) => {
      showSuccessToast("API key created");
      setFullKey(data.full_key);
      form.reset();
      qc.invalidateQueries({ queryKey: ["api-keys"] });
    },
    onError: handleError.bind(showErrorToast),
  });

  function handleClose(open: boolean) {
    if (!open) {
      setFullKey(null);
      form.reset();
    }
    setOpen(open);
  }

  function copyKey() {
    if (fullKey) {
      navigator.clipboard.writeText(fullKey);
      showSuccessToast("Key copied");
    }
  }

  function onSubmit(data: FormData) {
    const payload: ApiKeyCreate = {
      name: data.name,
      scopes: data.scopes.length > 0 ? data.scopes : undefined,
      expires_at: data.expires_at
        ? new Date(data.expires_at).toISOString()
        : null,
    };
    mutation.mutate(payload);
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="mr-2 h-4 w-4" />
          New API Key
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>New API Key</DialogTitle>
          <DialogDescription>
            {fullKey
              ? "Copy your key now — it won't be shown again."
              : "Give your key a name."}
          </DialogDescription>
        </DialogHeader>

        {fullKey ? (
          <div className="space-y-4">
            <div className="flex items-center gap-2 rounded-md border bg-muted/40 p-3">
              <code className="flex-1 truncate text-xs font-mono">
                {fullKey}
              </code>
              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7 shrink-0"
                onClick={copyKey}
              >
                <Copy className="h-3.5 w-3.5" />
              </Button>
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button>Done</Button>
              </DialogClose>
            </DialogFooter>
          </div>
        ) : (
          <Form {...form}>
            <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Name</FormLabel>
                    <FormControl>
                      <Input placeholder="My script" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="scopes"
                render={() => (
                  <FormItem>
                    <FormLabel>Scopes</FormLabel>
                    <div className="grid grid-cols-2 gap-2">
                      {SCOPE_OPTIONS.map((scope) => (
                        <FormField
                          key={scope}
                          control={form.control}
                          name="scopes"
                          render={({ field }) => (
                            <FormItem className="flex items-center gap-2 space-y-0">
                              <FormControl>
                                <Checkbox
                                  checked={field.value?.includes(scope)}
                                  onCheckedChange={(checked) => {
                                    const current = field.value ?? [];
                                    field.onChange(
                                      checked
                                        ? [...current, scope]
                                        : current.filter((s) => s !== scope),
                                    );
                                  }}
                                />
                              </FormControl>
                              <FormLabel className="cursor-pointer font-mono text-xs">
                                {scope}
                              </FormLabel>
                            </FormItem>
                          )}
                        />
                      ))}
                    </div>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="expires_at"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Expires At (optional)</FormLabel>
                    <FormControl>
                      <Input type="date" {...field} />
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
                  Create
                </LoadingButton>
              </DialogFooter>
            </form>
          </Form>
        )}
      </DialogContent>
    </Dialog>
  );
}

function DeleteApiKeyButton({ keyId }: { keyId: string }) {
  const qc = useQueryClient();
  const { showSuccessToast, showErrorToast } = useCustomToast();
  const mutation = useMutation({
    mutationFn: () => ApiKeysService.deleteApiKeyRoute({ keyId }),
    onSuccess: () => {
      showSuccessToast("API key deleted");
      qc.invalidateQueries({ queryKey: ["api-keys"] });
    },
    onError: handleError.bind(showErrorToast),
  });
  return (
    <Button
      variant="ghost"
      size="icon"
      className="h-8 w-8 text-destructive hover:text-destructive"
      onClick={() => mutation.mutate()}
      disabled={mutation.isPending}
    >
      <Trash2 className="h-4 w-4" />
    </Button>
  );
}

function ApiKeysPage() {
  const { data: keys, isLoading } = useQuery({
    queryKey: ["api-keys"],
    queryFn: () => ApiKeysService.readApiKeys(),
  });

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">API Keys</h1>
          <p className="text-muted-foreground">Manage programmatic access</p>
        </div>
        <NewApiKeyDialog />
      </div>

      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Name</TableHead>
            <TableHead>Prefix</TableHead>
            <TableHead>Scopes</TableHead>
            <TableHead>Active</TableHead>
            <TableHead>Last Used</TableHead>
            <TableHead>Expires</TableHead>
            <TableHead>
              <span className="sr-only">Actions</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {isLoading &&
            Array.from({ length: 3 }).map((_, i) => (
              <TableRow key={i}>
                {Array.from({ length: 7 }).map((_, j) => (
                  <TableCell key={j}>
                    <div className="h-4 w-20 animate-pulse rounded bg-muted" />
                  </TableCell>
                ))}
              </TableRow>
            ))}
          {keys?.data.map((key) => (
            <TableRow key={key.id}>
              <TableCell className="font-medium">{key.name}</TableCell>
              <TableCell>
                <code className="text-xs font-mono text-muted-foreground">
                  {key.key_prefix}…
                </code>
              </TableCell>
              <TableCell>
                <span className="text-xs text-muted-foreground">
                  {key.scopes.length ? key.scopes.join(", ") : "all"}
                </span>
              </TableCell>
              <TableCell>
                <span
                  className={`text-xs font-medium ${key.is_active ? "text-green-700" : "text-muted-foreground"}`}
                >
                  {key.is_active ? "Yes" : "No"}
                </span>
              </TableCell>
              <TableCell className="text-muted-foreground text-sm">
                {key.last_used_at
                  ? new Date(key.last_used_at).toLocaleDateString()
                  : "Never"}
              </TableCell>
              <TableCell className="text-muted-foreground text-sm">
                {key.expires_at
                  ? new Date(key.expires_at).toLocaleDateString()
                  : "Never"}
              </TableCell>
              <TableCell>
                <div className="flex justify-end">
                  <DeleteApiKeyButton keyId={key.id} />
                </div>
              </TableCell>
            </TableRow>
          ))}
          {!isLoading && !keys?.data.length && (
            <TableRow className="hover:bg-transparent">
              <TableCell
                colSpan={7}
                className="h-32 text-center text-muted-foreground"
              >
                No API keys yet.
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </div>
  );
}
