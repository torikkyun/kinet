import { act, cleanup, renderHook, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}))

import { ApiError } from "@/api/client"
import type { AuditLogFilters } from "@/api/endpoints/audit"
import { useAuditExport, type AuditDataSource } from "@/features/audit/hooks/use-audit"
import { i18n } from "@/lib/i18n"

const filters = { workspace: "acme", resource_type: "project" } as const

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function sourceWith(exportLogs: AuditDataSource["exportLogs"]): AuditDataSource {
  return { listLogs: vi.fn(), listActors: vi.fn(), exportLogs }
}

let createObjectURL: ReturnType<typeof vi.fn>
let revokeObjectURL: ReturnType<typeof vi.fn>

beforeEach(() => {
  i18n.changeLanguage("en")
  vi.mocked(toast.error).mockClear()
  createObjectURL = vi.fn(() => "blob:csv")
  revokeObjectURL = vi.fn()
  URL.createObjectURL = createObjectURL as unknown as typeof URL.createObjectURL
  URL.revokeObjectURL = revokeObjectURL as unknown as typeof URL.revokeObjectURL
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe("useAuditExport", () => {
  it("saves the blob as audit-<scope>-<date>.csv with the given filters", async () => {
    const exportLogs = vi.fn().mockResolvedValue(new Blob(["\uFEFFid"], { type: "text/csv" }))
    const saved: { download: string; href: string }[] = []
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push({ download: this.download, href: this.href })
    })
    const { result } = renderHook(() => useAuditExport(sourceWith(exportLogs), filters, "acme"))

    await act(() => result.current.exportCsv())

    expect(exportLogs).toHaveBeenCalledWith(filters, expect.any(AbortSignal))
    expect(saved).toHaveLength(1)
    expect(saved[0].download).toMatch(/^audit-acme-\d{4}-\d{2}-\d{2}\.csv$/)
    expect(saved[0].href).toBe("blob:csv")
    await waitFor(() => expect(revokeObjectURL).toHaveBeenCalledWith("blob:csv"), { timeout: 3000 })
  })

  it("ignores a second click while the first export is in flight", async () => {
    const pending = deferred<Blob>()
    const exportLogs = vi.fn(() => pending.promise)
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
    const { result } = renderHook(() => useAuditExport(sourceWith(exportLogs), filters, "acme"))

    act(() => {
      void result.current.exportCsv()
      void result.current.exportCsv()
    })
    expect(exportLogs).toHaveBeenCalledTimes(1)

    await act(async () => pending.resolve(new Blob(["x"])))
    await waitFor(() => expect(result.current.exporting).toBe(false))
    expect(createObjectURL).toHaveBeenCalledTimes(1)
  })

  it("shows the translated API error and saves nothing", async () => {
    const exportLogs = vi.fn().mockRejectedValue(new ApiError(404, "NOT_FOUND"))
    const { result } = renderHook(() => useAuditExport(sourceWith(exportLogs), filters, "acme"))

    await act(() => result.current.exportCsv())

    expect(toast.error).toHaveBeenCalledWith(i18n.t("errors.NOT_FOUND"))
    expect(createObjectURL).not.toHaveBeenCalled()
    expect(result.current.exporting).toBe(false)
  })

  it("reports a network error and saves no file when the body is cut off", async () => {
    const exportLogs = vi.fn().mockRejectedValue(new TypeError("network error"))
    const { result } = renderHook(() => useAuditExport(sourceWith(exportLogs), filters, "acme"))

    await act(() => result.current.exportCsv())

    expect(toast.error).toHaveBeenCalledWith(i18n.t("errors.NETWORK"))
    expect(createObjectURL).not.toHaveBeenCalled()
  })

  it("aborts the request on unmount without an error toast", async () => {
    let signal: AbortSignal | undefined
    const exportLogs = vi.fn((_filters: unknown, s: AbortSignal) => {
      signal = s
      return new Promise<Blob>((_, reject) => {
        s.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")))
      })
    })
    const { result, unmount } = renderHook(() =>
      useAuditExport(sourceWith(exportLogs), filters, "acme"),
    )

    let running!: Promise<void>
    act(() => {
      running = result.current.exportCsv()
    })
    unmount()
    await act(() => running)

    expect(signal?.aborted).toBe(true)
    expect(toast.error).not.toHaveBeenCalled()
    expect(createObjectURL).not.toHaveBeenCalled()
  })

  it("keeps the export going when the filters change while it loads", async () => {
    const pending = deferred<Blob>()
    const exportLogs = vi.fn(() => pending.promise)
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
    const { result, rerender } = renderHook(
      ({ current }: { current: AuditLogFilters }) =>
        useAuditExport(sourceWith(exportLogs), current, "acme"),
      { initialProps: { current: filters as AuditLogFilters } },
    )

    let running!: Promise<void>
    act(() => {
      running = result.current.exportCsv()
    })
    rerender({ current: { workspace: "acme" } })
    await act(async () => pending.resolve(new Blob(["x"])))
    await act(() => running)

    expect(exportLogs).toHaveBeenCalledWith(filters, expect.any(AbortSignal))
    expect(toast.error).not.toHaveBeenCalled()
    expect(createObjectURL).toHaveBeenCalledTimes(1)
  })
})
