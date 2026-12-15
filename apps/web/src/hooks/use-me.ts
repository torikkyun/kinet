import { useEffect, useRef } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"

import { ApiError } from "@/api/client"
import { getMe } from "@/api/endpoints/auth"
import { queryKeys } from "@/api/query-keys"
import { isLanguage, setLanguage } from "@/lib/i18n"

export function isUnauthenticated(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 401
}

export function useMe() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: queryKeys.me,
    queryFn: getMe,
    retry: (failureCount, error) => !isUnauthenticated(error) && failureCount < 1,
  })

  const previousUserId = useRef<string | undefined>(undefined)
  const userId = query.data?.id
  useEffect(() => {
    if (!userId) return
    if (previousUserId.current && previousUserId.current !== userId) {
      queryClient.removeQueries({
        predicate: (cached) =>
          cached.queryKey[0] !== queryKeys.me[0] && cached.queryKey[0] !== queryKeys.setup[0],
      })
    }
    previousUserId.current = userId
  }, [queryClient, userId])

  const locale = query.data?.locale
  useEffect(() => {
    if (isLanguage(locale)) setLanguage(locale)
  }, [locale])

  return query
}
