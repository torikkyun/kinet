import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query"

import { ApiError } from "@/api/client"
import { cursorPageParams } from "@/api/cursor"
import { listFailedEmails, retryFailedEmail } from "@/api/endpoints/instance"
import { queryKeys } from "@/api/query-keys"

export function useFailedEmails() {
  return useInfiniteQuery({
    queryKey: queryKeys.instanceFailedEmails,
    queryFn: ({ pageParam }) => listFailedEmails(pageParam),
    ...cursorPageParams,
  })
}

export function useRetryFailedEmail() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (failedEmailId: string) => retryFailedEmail(failedEmailId),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: queryKeys.instanceFailedEmails,
        exact: true,
      }),
    onError: (error) => {
      // The row is gone or already queued, so reload the list to match the API.
      if (
        error instanceof ApiError &&
        (error.code === "CONFLICT" || error.code === "NOT_FOUND")
      ) {
        return queryClient.invalidateQueries({
          queryKey: queryKeys.instanceFailedEmails,
          exact: true,
        })
      }
    },
  })
}
