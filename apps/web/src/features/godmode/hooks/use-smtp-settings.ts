import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import {
  getSmtpSettings,
  testSmtp,
  updateSmtpSettings,
  type SmtpSettingsUpdate,
  type SmtpTestRequest,
} from "@/api/endpoints/instance"
import { queryKeys } from "@/api/query-keys"

export function useSmtpSettings() {
  return useQuery({
    queryKey: queryKeys.instanceSmtp,
    queryFn: getSmtpSettings,
  })
}

export function useUpdateSmtpSettings() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: SmtpSettingsUpdate) => updateSmtpSettings(input),
    // Drop the mutation variables once the page unmounts or the mutation resets, so a saved password is not kept in MutationCache.
    gcTime: 0,
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.instanceSmtp, updated)
    },
  })
}

export function useTestSmtp() {
  return useMutation({
    mutationFn: (input: SmtpTestRequest) => testSmtp(input),
  })
}
