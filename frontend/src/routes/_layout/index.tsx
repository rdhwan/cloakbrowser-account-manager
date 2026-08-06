import { createFileRoute } from "@tanstack/react-router"
import { Globe, KeyRound } from "lucide-react"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import useAuth from "@/hooks/useAuth"
import { useApiKeys } from "@/hooks/useApiKeys"
import { useSites } from "@/hooks/useSites"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({
    meta: [
      {
        title: "Dashboard - CBAM",
      },
    ],
  }),
})

function Dashboard() {
  const { user: currentUser } = useAuth()
  const { data: sitesData, isLoading: sitesLoading } = useSites()
  const { data: apiKeysData, isLoading: apiKeysLoading } = useApiKeys()

  const sitesCount = sitesLoading ? "—" : sitesData?.count ?? 0
  const activeKeysCount = apiKeysLoading
    ? "—"
    : apiKeysData?.data.filter((k) => k.is_active).length ?? 0

  return (
    <div className="flex flex-col gap-8">
      <h1 className="text-2xl truncate max-w-sm">
        Hi, {currentUser?.full_name || currentUser?.email} 👋
      </h1>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <a href="/sites">
          <Card className="hover:border-primary/50 transition-colors cursor-pointer">
            <CardHeader>
              <div className="flex items-center gap-3">
                <Globe className="text-primary h-5 w-5" />
                <CardTitle>Sites</CardTitle>
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-3xl font-bold">{sitesCount}</p>
              <p className="text-muted-foreground text-sm mt-1">Total sites</p>
            </CardContent>
          </Card>
        </a>

        <a href="/api-keys">
          <Card className="hover:border-primary/50 transition-colors cursor-pointer">
            <CardHeader>
              <div className="flex items-center gap-3">
                <KeyRound className="text-primary h-5 w-5" />
                <CardTitle>API Keys</CardTitle>
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-3xl font-bold">{activeKeysCount}</p>
              <p className="text-muted-foreground text-sm mt-1">Active keys</p>
            </CardContent>
          </Card>
        </a>
      </div>
    </div>
  )
}
