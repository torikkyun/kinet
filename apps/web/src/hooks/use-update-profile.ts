import { useMutation, useQueryClient } from "@tanstack/react-query"

import { updateProfile, type ProfileUpdate } from "@/api/endpoints/auth"
import { queryKeys } from "@/api/query-keys"

export function useUpdateProfile() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: ProfileUpdate) => updateProfile(input),
    onSuccess: (me) => {
      queryClient.setQueryData(queryKeys.me, me)
    },
  })
}
