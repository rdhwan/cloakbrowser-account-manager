import { createFileRoute } from "@tanstack/react-router"
import { useEffect, useRef, useState } from "react"
import { Copy, Monitor, Square } from "lucide-react"

import { StatusBadge } from "@/components/Common/StatusBadge"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import { useBrowserStatus, useLaunchBrowser, useStopBrowser, useScreenshot } from "@/hooks/useBrowser"
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute(
  "/_layout/sites/$siteId/accounts/$accountId/browser",
)({
  component: BrowserPage,
  head: () => ({ meta: [{ title: "Browser" }] }),
})

function BrowserPage() {
  const { accountId } = Route.useParams()
  const { data: status } = useBrowserStatus(accountId)
  const launch = useLaunchBrowser(accountId)
  const stop = useStopBrowser(accountId)
  const screenshot = useScreenshot(accountId)
  const { showSuccessToast } = useCustomToast()
  const canvasRef = useRef<HTMLDivElement>(null)
  // ponytail: RFB is ESM-only, dynamic import avoids SSR/build issues
  const [rfbReady, setRfbReady] = useState(false)

  useEffect(() => {
    if (!status?.vnc_port || !canvasRef.current) return
    let rfb: { disconnect: () => void; resizeSession: boolean } | null = null

    // @ts-ignore — noVNC ships no type declarations
    import("@novnc/novnc/core/rfb.js").then(({ default: RFB }) => {
      const token = localStorage.getItem("access_token") ?? ""
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:"
      const url = `${proto}//${window.location.host}/api/v1/accounts/${accountId}/vnc?token=${token}`
      // ponytail: local const lets TS narrow before assigning to outer rfb
      const instance = new RFB(canvasRef.current!, url, {
        wsProtocols: ["binary"],
        scaleViewport: true,
        showDotCursor: true,
      })
      instance.resizeSession = false
      rfb = instance
      setRfbReady(true)
    })

    return () => rfb?.disconnect()
  }, [status?.vnc_port, accountId])

  function copyToClipboard(text: string, label: string) {
    navigator.clipboard.writeText(text)
    showSuccessToast(`${label} copied`)
  }

  const busy = launch.isPending || stop.isPending

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-bold tracking-tight">Browser</h1>
          <StatusBadge status={status?.status ?? "stopped"} type="browser" />
        </div>
        <div className="flex items-center gap-2">
          {screenshot.refetch && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => screenshot.refetch()}
              disabled={busy}
            >
              Screenshot
            </Button>
          )}
          <LoadingButton
            variant="outline"
            size="sm"
            loading={launch.isPending}
            onClick={() => launch.mutate()}
            disabled={busy}
          >
            <Monitor className="mr-1 h-3.5 w-3.5" />
            Launch
          </LoadingButton>
          <LoadingButton
            variant="outline"
            size="sm"
            loading={stop.isPending}
            onClick={() => stop.mutate()}
            disabled={busy}
          >
            <Square className="mr-1 h-3.5 w-3.5" />
            Stop
          </LoadingButton>
        </div>
      </div>

      {/* CDP info panel */}
      {(status?.cdp_url || status?.cdp_http_url) && (
        <div className="rounded-md border bg-muted/40 p-3 text-xs font-mono space-y-1">
          {status.cdp_url && (
            <div className="flex items-center justify-between gap-4">
              <span className="text-muted-foreground shrink-0">WS</span>
              <span className="truncate">{status.cdp_url}</span>
              <Button
                variant="ghost"
                size="icon"
                className="h-6 w-6 shrink-0"
                onClick={() => copyToClipboard(status.cdp_url!, "WS URL")}
              >
                <Copy className="h-3 w-3" />
              </Button>
            </div>
          )}
          {status.cdp_http_url && (
            <div className="flex items-center justify-between gap-4">
              <span className="text-muted-foreground shrink-0">HTTP</span>
              <span className="truncate">{status.cdp_http_url}</span>
              <Button
                variant="ghost"
                size="icon"
                className="h-6 w-6 shrink-0"
                onClick={() => copyToClipboard(status.cdp_http_url!, "HTTP URL")}
              >
                <Copy className="h-3 w-3" />
              </Button>
            </div>
          )}
        </div>
      )}

      {/* Screenshot preview */}
      {screenshot.data && (
        <img
          src={screenshot.data}
          alt="Browser screenshot"
          className="rounded-md border w-full object-contain max-h-64"
        />
      )}

      {/* noVNC canvas */}
      <div
        ref={canvasRef}
        className="rounded-md border bg-black w-full aspect-video overflow-hidden"
        style={{ minHeight: 400 }}
      >
        {!rfbReady && (
          <div className="flex h-full items-center justify-center text-muted-foreground text-sm">
            {status?.status === "running"
              ? "Connecting to VNC…"
              : "Browser not running. Launch to connect."}
          </div>
        )}
      </div>
    </div>
  )
}
