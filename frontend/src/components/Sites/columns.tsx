import type { ColumnDef } from "@tanstack/react-table"

import type { SitePublicWithStats } from "@/client"
import { Badge } from "@/components/ui/badge"

// ponytail: onRowClick passed from route so columns don't depend on router registration order
export function getSiteColumns(
  onRowClick: (id: string) => void,
): ColumnDef<SitePublicWithStats>[] {
  return [
    {
      accessorKey: "name",
      header: "Name",
      cell: ({ row }) => (
        <button
          className="font-medium hover:underline text-left"
          onClick={() => onRowClick(row.original.id)}
        >
          {row.original.name}
        </button>
      ),
    },
    {
      accessorKey: "url",
      header: "URL",
      cell: ({ row }) => (
        <a
          href={row.original.url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-muted-foreground hover:text-foreground transition-colors truncate max-w-48 block"
          onClick={(e) => e.stopPropagation()}
        >
          {row.original.url}
        </a>
      ),
    },
    {
      accessorKey: "account_count",
      header: "Accounts",
      cell: ({ row }) => (
        <span className="tabular-nums">{row.original.account_count}</span>
      ),
    },
    {
      accessorKey: "running_count",
      header: "Running",
      cell: ({ row }) => (
        <Badge
          variant={(row.original.running_count ?? 0) > 0 ? "default" : "secondary"}
        >
          {row.original.running_count ?? 0}
        </Badge>
      ),
    },
    {
      accessorKey: "created_at",
      header: "Created",
      cell: ({ row }) => (
        <span className="text-muted-foreground text-sm">
          {row.original.created_at
            ? new Date(row.original.created_at).toLocaleDateString()
            : "—"}
        </span>
      ),
    },
  ]
}
