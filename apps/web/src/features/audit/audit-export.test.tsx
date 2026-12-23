import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/hooks/use-mobile", () => ({
  useIsMobile: () => false,
}))

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}))

import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import type { PropsWithChildren } from "react"

import { AuditLogView } from "@/features/audit/components/audit-log-view"
import type { AuditDataSource } from "@/features/audit/hooks/use-audit"
import type { AuditSearch } from "@/features/audit/audit-utils"
import { i18n } from "@/lib/i18n"

function createWrapper({ children }: PropsWithChildren) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { gcTime: 0, retry: false } },
  })
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
}

function emptySource(exportLogs: AuditDataSource["exportLogs"]): AuditDataSource {
  return {
    listLogs: async () => ({ items: [], names: {}, next_cursor: null }),
    listActors: async () => [],
    exportLogs,
  }
}

function renderView(source: AuditDataSource, search: AuditSearch = {}) {
  return render(
    <AuditLogView
      scopeKey="workspace:acme"
      description=""
      source={source}
      search={search}
      updateSearch={() => {}}
      clearFilters={() => {}}
      exportScope="acme"
    />,
    { wrapper: createWrapper },
  )
}

beforeEach(() => {
  i18n.changeLanguage("en")
  URL.createObjectURL = vi.fn(() => "blob:csv") as unknown as typeof URL.createObjectURL
  URL.revokeObjectURL = vi.fn() as unknown as typeof URL.revokeObjectURL
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe("AuditLogView CSV export", () => {
  it("stays enabled for an empty filtered list", async () => {
    renderView(emptySource(async () => new Blob(["\uFEFFid"])))

    const button = await screen.findByRole("button", { name: i18n.t("audit.exportCsv") })
    expect(button).toHaveProperty("disabled", false)
  })

  it("locks the button with progress text while loading, then restores it", async () => {
    let finish!: (blob: Blob) => void
    const exportLogs = vi.fn(() => new Promise<Blob>((resolve) => { finish = resolve }))
    renderView(emptySource(exportLogs))

    fireEvent.click(await screen.findByRole("button", { name: i18n.t("audit.exportCsv") }))

    const loading = await screen.findByRole("button", { name: i18n.t("audit.exporting") })
    expect(loading).toHaveProperty("disabled", true)

    await act(async () => finish(new Blob(["x"])))

    await waitFor(() =>
      expect(screen.getByRole("button", { name: i18n.t("audit.exportCsv") })).toHaveProperty("disabled", false),
    )
  })

  it("exports with the filters from the URL, including the godmode scope", async () => {
    const exportLogs = vi.fn<AuditDataSource["exportLogs"]>(async () => new Blob(["x"]))
    renderView(emptySource(exportLogs), { resource_type: "project" })

    fireEvent.click(await screen.findByRole("button", { name: i18n.t("audit.exportCsv") }))

    await waitFor(() => expect(exportLogs).toHaveBeenCalledTimes(1))
    expect(exportLogs.mock.calls[0][0]).toEqual({ resource_type: "project" })
  })
})
