import { cn } from "@/lib/utils"

const ACCOUNT_COLORS: Record<string, string> = {
  active: "bg-green-100 text-green-800",
  inactive: "bg-gray-100 text-gray-700",
  banned: "bg-red-100 text-red-800",
  flagged: "bg-yellow-100 text-yellow-800",
}
const BROWSER_COLORS: Record<string, string> = {
  running: "bg-green-100 text-green-800",
  starting: "bg-blue-100 text-blue-800",
  stopped: "bg-gray-100 text-gray-700",
  error: "bg-red-100 text-red-800",
}

export const StatusBadge = ({
  status,
  type = "account",
}: {
  status: string
  type?: "account" | "browser"
}) => {
  const colors = type === "browser" ? BROWSER_COLORS : ACCOUNT_COLORS
  return (
    <span
      className={cn(
        "rounded-full px-2 py-0.5 text-xs font-medium",
        colors[status] ?? "bg-gray-100 text-gray-600",
      )}
    >
      {status}
    </span>
  )
}
