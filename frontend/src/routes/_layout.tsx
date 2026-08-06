import { useQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  Outlet,
  redirect,
  useMatches,
} from "@tanstack/react-router"

import { AccountsService, SitesService } from "@/client"
import { Footer } from "@/components/Common/Footer"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({ to: "/login" })
    }
  },
})

// ponytail: fetches only what the current route depth actually needs
function AppBreadcrumb() {
  const matches = useMatches()

  // ponytail: findLast not in tsconfig lib target, reverse+find is equivalent
  type AnyParams = Record<string, string>
  const siteId = [...matches]
    .reverse()
    .find((m) => (m.params as AnyParams)?.siteId)?.params as
    | { siteId?: string }
    | undefined
  const accountId = [...matches]
    .reverse()
    .find((m) => (m.params as AnyParams)?.accountId)?.params as
    | { accountId?: string }
    | undefined

  const onSites = matches.some((m) => m.routeId === "/_layout/sites/")
  const onSiteDetail = !!siteId?.siteId
  const onAccountDetail = !!accountId?.accountId
  const onBrowser = matches.some(
    (m) => m.routeId === "/_layout/sites/$siteId/accounts/$accountId/browser",
  )
  const onApiKeys = matches.some((m) => m.routeId === "/_layout/api-keys/")
  const onDashboard = matches.some((m) => m.routeId === "/_layout/")

  const { data: site } = useQuery({
    queryKey: ["site", siteId?.siteId],
    queryFn: () => SitesService.getSiteRoute({ siteId: siteId!.siteId! }),
    enabled: !!siteId?.siteId,
  })

  const { data: account } = useQuery({
    queryKey: ["account-detail", accountId?.accountId, siteId?.siteId],
    queryFn: () =>
      AccountsService.getAccountRoute({
        siteId: siteId!.siteId!,
        accountId: accountId!.accountId!,
      }),
    enabled: !!accountId?.accountId && !!siteId?.siteId,
  })

  // build segments: only show depth relevant to current route
  const segments: {
    label: string
    to?: string
    params?: Record<string, string>
  }[] = []

  if (onDashboard && !onSites && !onSiteDetail && !onApiKeys) {
    return null // dashboard has no useful breadcrumb
  }

  if (onApiKeys) {
    segments.push({ label: "API Keys" })
  } else if (onSiteDetail) {
    segments.push({ label: "Sites", to: "/sites" })
    segments.push({
      label: site?.name ?? siteId!.siteId!,
      to: onAccountDetail ? "/sites/$siteId" : undefined,
      params: onAccountDetail ? { siteId: siteId!.siteId! } : undefined,
    })
    if (onAccountDetail) {
      segments.push({
        label: account?.label ?? accountId!.accountId!,
        to: onBrowser ? "/sites/$siteId/accounts/$accountId" : undefined,
        params: onBrowser
          ? { siteId: siteId!.siteId!, accountId: accountId!.accountId! }
          : undefined,
      })
      if (onBrowser) {
        segments.push({ label: "Browser" })
      }
    }
  } else if (onSites) {
    segments.push({ label: "Sites" })
  }

  if (segments.length === 0) return null

  return (
    <nav
      aria-label="Breadcrumb"
      className="flex items-center gap-1.5 text-sm text-muted-foreground"
    >
      {segments.map((seg, i) => {
        const isLast = i === segments.length - 1
        return (
          <span key={i} className="flex items-center gap-1.5">
            {i > 0 && <span className="text-muted-foreground/40">/</span>}
            {seg.to && !isLast ? (
              <Link
                to={seg.to as never}
                params={seg.params as never}
                className="hover:text-foreground transition-colors"
              >
                {seg.label}
              </Link>
            ) : (
              <span className={isLast ? "text-foreground font-medium" : ""}>
                {seg.label}
              </span>
            )}
          </span>
        )
      })}
    </nav>
  )
}

function Layout() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center gap-2 border-b px-4">
          <SidebarTrigger className="-ml-1 text-muted-foreground" />
          <div className="ml-2">
            <AppBreadcrumb />
          </div>
        </header>
        <main className="flex-1 p-6 md:p-8">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
        <Footer />
      </SidebarInset>
    </SidebarProvider>
  )
}

export default Layout
