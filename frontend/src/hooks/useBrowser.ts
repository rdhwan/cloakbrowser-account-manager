import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { BrowserService } from "@/client"

export const useBrowserStatus = (accountId: string) =>
  useQuery({
    queryKey: ["browser-status", accountId],
    queryFn: () => BrowserService.browserStatus({ accountId }),
    refetchInterval: (query) =>
      query.state.data?.status === "starting" ? 2000 : false,
  })

export const useLaunchBrowser = (accountId: string) => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => BrowserService.launchBrowser({ accountId }),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["browser-status", accountId] }),
  })
}

export const useStopBrowser = (accountId: string) => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => BrowserService.stopBrowser({ accountId }),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["browser-status", accountId] }),
  })
}

export const useScreenshot = (accountId: string) => {
  const getToken = () => localStorage.getItem("access_token") ?? ""
  return useQuery({
    queryKey: ["screenshot", accountId],
    queryFn: async () => {
      const res = await fetch(`/api/v1/accounts/${accountId}/screenshot`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      })
      if (!res.ok) throw new Error("failed")
      return URL.createObjectURL(await res.blob())
    },
    enabled: false,
  })
}
