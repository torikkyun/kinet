import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query"

import { ApiError } from "@/api/client"
import type { Me } from "@/api/endpoints/auth"
import {
  listGodUsers,
  patchGodUser,
  type GodUserPatch,
} from "@/api/endpoints/users"
import { queryKeys } from "@/api/query-keys"

export function useGodUsers() {
  return useInfiniteQuery({
    queryKey: queryKeys.godUsers,
    queryFn: ({ pageParam }) => listGodUsers(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  })
}

export function usePatchGodUser() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ userId, patch }: { userId: string; patch: GodUserPatch }) =>
      patchGodUser(userId, patch),
    onSuccess: (_updated, { userId, patch }) => {
      const updates = [
        queryClient.invalidateQueries({ queryKey: queryKeys.godUsers, exact: true }),
      ]

      const currentUser = queryClient.getQueryData<Me>(queryKeys.me)
      if ("email" in patch && currentUser?.id === userId) {
        updates.push(queryClient.invalidateQueries({ queryKey: queryKeys.me, exact: true }))
      }

      return Promise.all(updates)
    },
    onError: (error) => {
      // The user is gone or was re-keyed, so reload the list to match the API.
      if (error instanceof ApiError && error.code === "NOT_FOUND") {
        return queryClient.invalidateQueries({ queryKey: queryKeys.godUsers, exact: true })
      }
    },
  })
}
