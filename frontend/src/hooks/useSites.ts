import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { SiteCreate } from "@/client"
import { SitesService } from "@/client"

export const useSites = () =>
  useQuery({ queryKey: ["sites"], queryFn: () => SitesService.listSites() })

export const useCreateSite = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: SiteCreate) =>
      SitesService.createSiteRoute({ requestBody: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sites"] }),
  })
}
