import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { CloakProfileUpdate } from "@/client"
import { ProfilesService } from "@/client"

export const useProfile = (accountId: string) =>
  useQuery({
    queryKey: ["profile", accountId],
    queryFn: () => ProfilesService.getProfileRoute({ accountId }),
    enabled: !!accountId,
  })

export const useUpsertProfile = (accountId: string) => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: CloakProfileUpdate) =>
      ProfilesService.patchProfileRoute({ accountId, requestBody: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["profile", accountId] }),
  })
}
