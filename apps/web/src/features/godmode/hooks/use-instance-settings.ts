import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import {
  getInstanceSettings,
  updateInstanceSettings,
  type InstanceSettingsUpdate,
} from "@/api/endpoints/instance"
import { queryKeys } from "@/api/query-keys"

export function useInstanceSettings() {
  return useQuery({
    queryKey: queryKeys.instanceSettings,
    queryFn: getInstanceSettings,
  })
}

export function useUpdateInstanceSettings() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: InstanceSettingsUpdate) => updateInstanceSettings(input),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.instanceSettings, updated)
    },
  })
}
