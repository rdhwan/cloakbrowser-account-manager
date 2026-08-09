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

export const useSetClipboard = (accountId: string) => {
  const getToken = () => localStorage.getItem("access_token") ?? ""
  return useMutation({
    mutationFn: async (text: string) => {
      const res = await fetch(`/api/v1/accounts/${accountId}/clipboard`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${getToken()}`,
        },
        body: JSON.stringify({ text }),
      })
      if (!res.ok) throw new Error("clipboard write failed")
      return res.json()
    },
  })
}

export const useGetClipboard = (accountId: string) => {
  const getToken = () => localStorage.getItem("access_token") ?? ""
  return useQuery({
    queryKey: ["clipboard", accountId],
    queryFn: async () => {
      const res = await fetch(`/api/v1/accounts/${accountId}/clipboard`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      })
      if (!res.ok) throw new Error("clipboard read failed")
      const data = await res.json()
      return data.text as string
    },
    enabled: false,
  })
}

export const useStartVnc = (accountId: string) => {
  const qc = useQueryClient()
  const getToken = () => localStorage.getItem("access_token") ?? ""
  return useMutation({
    mutationFn: async () => {
      const res = await fetch(`/api/v1/accounts/${accountId}/vnc/start`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
      })
      if (!res.ok) throw new Error("VNC start failed")
      return res.json() as Promise<{ vnc_port: number }>
    },
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["browser-status", accountId] }),
  })
}

export const useKeepaliveVnc = (accountId: string) => {
  const getToken = () => localStorage.getItem("access_token") ?? ""
  return useMutation({
    mutationFn: async () => {
      await fetch(`/api/v1/accounts/${accountId}/vnc/keepalive`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
      })
    },
  })
}

export const useStopVnc = (accountId: string) => {
  const qc = useQueryClient()
  const getToken = () => localStorage.getItem("access_token") ?? ""
  return useMutation({
    mutationFn: async () => {
      await fetch(`/api/v1/accounts/${accountId}/vnc`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${getToken()}` },
      })
    },
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["browser-status", accountId] }),
  })
}
