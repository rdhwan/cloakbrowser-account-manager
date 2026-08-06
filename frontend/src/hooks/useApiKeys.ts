import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { ApiKeyCreate, ApiKeyUpdate } from "@/client"
import { ApiKeysService } from "@/client"

export const useApiKeys = () =>
  useQuery({
    queryKey: ["api-keys"],
    queryFn: () => ApiKeysService.readApiKeys(),
  })

export const useCreateApiKey = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: ApiKeyCreate) =>
      ApiKeysService.createApiKeyRoute({ requestBody: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  })
}

export const useDeleteApiKey = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (keyId: string) => ApiKeysService.deleteApiKeyRoute({ keyId }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  })
}

export const useUpdateApiKey = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ keyId, data }: { keyId: string; data: ApiKeyUpdate }) =>
      ApiKeysService.updateApiKeyRoute({ keyId, requestBody: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["api-keys"] }),
  })
}
