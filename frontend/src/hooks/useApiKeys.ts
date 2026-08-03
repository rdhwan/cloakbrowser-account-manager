import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ApiKeysService } from "@/client"
import type { ApiKeyCreate, ApiKeyUpdate } from "@/client"

export const useApiKeys = () =>
  useQuery({
    queryKey: ["api-keys"],
    queryFn: () => ApiKeysService.listApiKeys(),
  })

export const useCreateApiKey = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: ApiKeyCreate) =>
      ApiKeysService.createApiKey({ requestBody: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  })
}

export const useDeleteApiKey = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (keyId: string) => ApiKeysService.deleteApiKey({ keyId }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  })
}

export const useUpdateApiKey = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ keyId, data }: { keyId: string; data: ApiKeyUpdate }) =>
      ApiKeysService.updateApiKey({ keyId, requestBody: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  })
}
