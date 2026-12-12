import { useEffect } from "react"
import { useQuery } from "@tanstack/react-query"

import { ApiError } from "@/api/client"
import { getMe } from "@/api/endpoints/auth"
import { queryKeys } from "@/api/query-keys"
import { isLanguage, setLanguage } from "@/lib/i18n"

export function isUnauthenticated(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 401
}

export function useMe() {
  const query = useQuery({
    queryKey: queryKeys.me,
    queryFn: getMe,
    retry: (failureCount, error) => !isUnauthenticated(error) && failureCount < 1,
  })

  const locale = query.data?.locale
  useEffect(() => {
    if (isLanguage(locale)) setLanguage(locale)
  }, [locale])

  return query
}
