import { createFileRoute } from "@tanstack/react-router"
import { Clipboard, ClipboardPaste, Copy, Monitor, Square } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { VncScreen } from "react-vnc"

import { StatusBadge } from "@/components/Common/StatusBadge"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  useBrowserStatus,
  useGetClipboard,
  useKeepaliveVnc,
  useLaunchBrowser,
  useScreenshot,
  useSetClipboard,
  useStartVnc,
  useStopBrowser,
  useStopVnc,
} from "@/hooks/useBrowser"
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
  const setClipboard = useSetClipboard(accountId)
  const getClipboard = useGetClipboard(accountId)
  const startVnc = useStartVnc(accountId)
  const keepaliveVnc = useKeepaliveVnc(accountId)
  const stopVnc = useStopVnc(accountId)
  const [clipText, setClipText] = useState("")
  const { showSuccessToast } = useCustomToast()

  const token = localStorage.getItem("access_token") ?? ""
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:"
  const vncUrl = `${proto}//${window.location.host}/api/v1/accounts/${accountId}/vnc?token=${token}`

  // Keepalive: ping every 60s while VNC is active
  const vncActive = Boolean(status?.vnc_port)
  useEffect(() => {
    if (!vncActive) return
    const id = setInterval(() => keepaliveVnc.mutate(), 60_000)
    return () => clearInterval(id)
  }, [vncActive]) // eslint-disable-line react-hooks/exhaustive-deps

  // Graceful stop on unmount if VNC running
  const vncActiveRef = useRef(vncActive)
  vncActiveRef.current = vncActive
  useEffect(() => {
    return () => {
      if (vncActiveRef.current) stopVnc.mutate()
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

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
                onClick={() =>
                  copyToClipboard(status.cdp_http_url!, "HTTP URL")
                }
              >
                <Copy className="h-3 w-3" />
              </Button>
            </div>
          )}
        </div>
      )}

      {/* Clipboard sync panel */}
      {status?.vnc_port && (
        <div className="rounded-md border bg-muted/40 p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-muted-foreground">Clipboard</span>
            <div className="flex gap-1">
              <Button
                variant="ghost"
                size="sm"
                className="h-6 text-xs px-2"
                onClick={async () => {
                  await getClipboard.refetch()
                  if (getClipboard.data) setClipText(getClipboard.data)
                }}
                disabled={getClipboard.isFetching}
              >
                <ClipboardPaste className="h-3 w-3 mr-1" />
                Pull from VNC
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="h-6 text-xs px-2"
                onClick={() => setClipboard.mutate(clipText)}
                disabled={setClipboard.isPending || !clipText}
              >
                <Clipboard className="h-3 w-3 mr-1" />
                Push to VNC
              </Button>
            </div>
          </div>
          <textarea
            value={clipText}
            onChange={(e) => setClipText(e.target.value)}
            placeholder="Type or paste text here, then push to VNC..."
            className="text-xs resize-none h-16 font-mono w-full rounded-md border border-input bg-background px-3 py-2 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          />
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
        className="rounded-md border bg-black w-full aspect-video overflow-hidden"
        style={{ minHeight: 400 }}
      >
        {status?.vnc_port ? (
          <VncScreen
            url={vncUrl}
            scaleViewport
            showDotCursor
            rfbOptions={{ wsProtocols: ["binary"] }}
            className="w-full h-full"
            style={{ minHeight: 400 }}
          />
        ) : status?.status === "running" ? (
          <div className="flex h-full items-center justify-center">
            <LoadingButton
              onClick={() => startVnc.mutate()}
              loading={startVnc.isPending}
            >
              Connect VNC
            </LoadingButton>
          </div>
        ) : (
          <div className="flex h-full items-center justify-center text-muted-foreground text-sm">
            Browser not running. Launch to connect.
          </div>
        )}
      </div>
    </div>
  )
}
