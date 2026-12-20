import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query"

import { ApiError } from "@/api/client"
import type { AuditActor } from "@/api/endpoints/audit"
import type {
  AuditLogFilters,
  AuditLogList,
} from "@/api/endpoints/audit"

export type AuditDataSource = {
  listLogs: (
    filters: AuditLogFilters,
    cursor: string | null,
  ) => Promise<AuditLogList>
  listActors: () => Promise<AuditActor[]>
}

function retryAuditQuery(failureCount: number, error: Error): boolean {
  return !(error instanceof ApiError && error.status === 404) && failureCount < 1
}

export function useAuditLogs(
  scopeKey: string,
  filters: AuditLogFilters,
  source: AuditDataSource,
  filterRevision: number,
) {
  return useInfiniteQuery({
    queryKey: ["audit", scopeKey, "logs", filters, filterRevision],
    queryFn: ({ pageParam }) => source.listLogs(filters, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
    retry: retryAuditQuery,
  })
}

export function useAuditActors(scopeKey: string, source: AuditDataSource) {
  return useQuery({
    queryKey: ["audit", scopeKey, "actors"],
    queryFn: source.listActors,
    placeholderData: keepPreviousData,
    retry: retryAuditQuery,
  })
}
