import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { I18nextProvider } from "react-i18next"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const mocks = vi.hoisted(() => ({
  useCurrentWorkspace: vi.fn(),
  useProjects: vi.fn(),
  useSearch: vi.fn(() => ({})),
  useNavigate: vi.fn(() => vi.fn()),
  listWorkspaceAuditLogs: vi.fn(),
  listWorkspaceAuditActors: vi.fn(),
}))

vi.mock("@tanstack/react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@tanstack/react-router")>()
  return {
    ...actual,
    useSearch: mocks.useSearch,
    useNavigate: mocks.useNavigate,
  }
})

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: mocks.useCurrentWorkspace,
}))

vi.mock("@/hooks/use-projects", () => ({
  useProjects: mocks.useProjects,
}))

vi.mock("@/api/endpoints/audit", () => ({
  listWorkspaceAuditLogs: mocks.listWorkspaceAuditLogs,
  listWorkspaceAuditActors: mocks.listWorkspaceAuditActors,
}))

vi.mock("@/hooks/use-mobile", () => ({
  useIsMobile: () => false,
}))

import { AuditPage } from "@/features/audit/audit-page"
import { i18n } from "@/lib/i18n"

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe("AuditPage project access", () => {
  beforeEach(() => {
    mocks.useCurrentWorkspace.mockReturnValue({
      workspace: {
        slug: "acme",
        name: "Acme",
        can: { read_audit: true },
      },
    })
    mocks.useProjects.mockReturnValue({
      data: {
        items: [
          {
            id: "project-visible",
            key: "VISIBLE",
            name: "Visible project",
            can: { read_audit: true },
          },
          {
            id: "project-hidden",
            key: "HIDDEN",
            name: "Hidden project",
            can: { read_audit: false },
          },
        ],
      },
      isLoading: false,
      isError: false,
    })
    mocks.listWorkspaceAuditLogs.mockResolvedValue({
      items: [],
      names: {},
      next_cursor: null,
    })
    mocks.listWorkspaceAuditActors.mockResolvedValue([])
  })

  it("only lists the project where the viewer can read audit logs", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { gcTime: 0, retry: false } },
    })
    render(
      <I18nextProvider i18n={i18n}>
        <QueryClientProvider client={queryClient}>
          <AuditPage />
        </QueryClientProvider>
      </I18nextProvider>,
    )

    const projectFilter = await screen.findByRole("combobox", { name: "Project" })
    fireEvent.click(projectFilter)

    expect(await screen.findByRole("option", { name: "VISIBLE · Visible project" })).toBeTruthy()
    expect(screen.queryByRole("option", { name: "HIDDEN · Hidden project" })).toBeNull()
  })
})
