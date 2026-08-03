import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { SitesService } from "@/client"
import type { SiteCreate } from "@/client"

export const useSites = () =>
  useQuery({ queryKey: ["sites"], queryFn: () => SitesService.listSites() })

export const useCreateSite = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: SiteCreate) => SitesService.createSite({ requestBody: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sites"] }),
  })
}
