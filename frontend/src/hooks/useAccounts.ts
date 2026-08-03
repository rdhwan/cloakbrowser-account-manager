import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { AccountsService } from "@/client"
import type { AccountCreate } from "@/client"

export const useAccounts = (siteId: string) =>
  useQuery({
    queryKey: ["accounts", siteId],
    queryFn: () => AccountsService.listAccounts({ siteId }),
  })

export const useCreateAccount = (siteId: string) => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: AccountCreate) =>
      AccountsService.createAccount({ siteId, requestBody: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["accounts", siteId] }),
  })
}
