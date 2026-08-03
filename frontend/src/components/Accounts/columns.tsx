import type { ColumnDef } from "@tanstack/react-table"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Monitor, Square } from "lucide-react"

import { type AccountPublic, type BrowserStatus, AccountsService } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

const statusVariant: Record<
  AccountPublic["status"] & string,
  "default" | "secondary" | "destructive" | "outline"
> = {
  active: "default",
  suspended: "secondary",
  banned: "destructive",
}

function browserBadgeClass(status: BrowserStatus | undefined) {
  switch (status) {
    case "running":
      return "bg-green-500/15 text-green-700 border-green-500/30"
    case "starting":
      return "bg-yellow-500/15 text-yellow-700 border-yellow-500/30"
    case "error":
      return "bg-red-500/15 text-red-700 border-red-500/30"
    default:
      return "bg-muted text-muted-foreground border-border"
  }
}

// ponytail: browser actions inline — no separate ActionsMenu needed, only two buttons
function BrowserActions({ account }: { account: AccountPublic }) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const launch = useMutation({
    mutationFn: () => AccountsService.launchBrowser({ accountId: account.id }),
    onSuccess: () => {
      showSuccessToast("Browser launched")
      queryClient.invalidateQueries({ queryKey: ["accounts", account.site_id] })
    },
    onError: handleError.bind(showErrorToast),
  })

  const stop = useMutation({
    mutationFn: () => AccountsService.stopBrowser({ accountId: account.id }),
    onSuccess: () => {
      showSuccessToast("Browser stopped")
      queryClient.invalidateQueries({ queryKey: ["accounts", account.site_id] })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div className="flex justify-end gap-2">
      <Button
        variant="outline"
        size="sm"
        onClick={() => launch.mutate()}
        disabled={launch.isPending || stop.isPending}
      >
        <Monitor className="mr-1 h-3.5 w-3.5" />
        Launch
      </Button>
      <Button
        variant="outline"
        size="sm"
        onClick={() => stop.mutate()}
        disabled={launch.isPending || stop.isPending}
      >
        <Square className="mr-1 h-3.5 w-3.5" />
        Stop
      </Button>
    </div>
  )
}

export const accountColumns: ColumnDef<AccountPublic>[] = [
  {
    accessorKey: "label",
    header: "Label",
    cell: ({ row }) => (
      <span className="font-medium">{row.original.label}</span>
    ),
  },
  {
    accessorKey: "username",
    header: "Username",
    cell: ({ row }) => (
      <span className="text-muted-foreground">
        {row.original.username ?? "—"}
      </span>
    ),
  },
  {
    accessorKey: "status",
    header: "Status",
    cell: ({ row }) => {
      const s = row.original.status ?? "active"
      return (
        <Badge variant={statusVariant[s] ?? "secondary"}>
          {s}
        </Badge>
      )
    },
  },
  {
    id: "browser_status",
    header: "Browser",
    // ponytail: no live browser status polling wired yet — shows static badge placeholder
    // add useSuspenseQuery per-row or a websocket feed when live status needed
    cell: () => (
      <span
        className={cn(
          "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold",
          browserBadgeClass(undefined),
        )}
      >
        stopped
      </span>
    ),
  },
  {
    id: "actions",
    header: () => <span className="sr-only">Actions</span>,
    cell: ({ row }) => <BrowserActions account={row.original} />,
  },
]
