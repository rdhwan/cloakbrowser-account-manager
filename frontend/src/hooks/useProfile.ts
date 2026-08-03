import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ProfilesService } from "@/client"
import type { CloakProfileUpdate } from "@/client"

// ponytail: ProfilesService.getProfile/patchProfile take positional args, not {id, requestBody}
export const useProfile = (accountId: string) =>
  useQuery({
    queryKey: ["profile", accountId],
    queryFn: () => ProfilesService.getProfile(accountId),
    enabled: !!accountId,
  })

export const useUpsertProfile = (accountId: string) => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: CloakProfileUpdate) =>
      ProfilesService.patchProfile(accountId, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["profile", accountId] }),
  })
}
