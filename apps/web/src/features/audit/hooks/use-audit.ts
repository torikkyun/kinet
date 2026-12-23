import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import { apiErrorMessage } from "@/api/error-message"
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
  exportLogs: (filters: AuditLogFilters, signal: AbortSignal) => Promise<Blob>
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

function localDate(): string {
  const now = new Date()
  const pad = (value: number) => String(value).padStart(2, "0")
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = name
  link.click()
  // Thu hồi sau khi trình duyệt đã nhận click; có vài trình duyệt hủy tải nếu thu hồi ngay.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// fileScope là slug workspace hoặc "instance". Bấm khi đang xuất thì bỏ qua; rời trang thì hủy.
export function useAuditExport(
  source: AuditDataSource,
  filters: AuditLogFilters,
  fileScope: string,
) {
  const { t } = useTranslation()
  const [exporting, setExporting] = useState(false)
  const busy = useRef(false)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => () => controller.current?.abort(), [])

  async function exportCsv() {
    if (busy.current) return
    busy.current = true
    setExporting(true)
    const abort = new AbortController()
    controller.current = abort
    try {
      const blob = await source.exportLogs(filters, abort.signal)
      saveBlob(blob, `audit-${fileScope}-${localDate()}.csv`)
    } catch (error) {
      if (!abort.signal.aborted) toast.error(apiErrorMessage(error, t))
    } finally {
      busy.current = false
      controller.current = null
      setExporting(false)
    }
  }

  return { exporting, exportCsv }
}
