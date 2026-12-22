import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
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
import type { AuditLog, AuditLogList } from "@/api/endpoints/audit"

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
            id: "project-archived",
            key: "ARCHIVED",
            name: "Archived project",
            archived_at: "2026-12-21T03:00:00Z",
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

    expect(mocks.useProjects).toHaveBeenCalledWith("acme", true, true)
    const projectFilter = await screen.findByRole("combobox", { name: "Project" })
    fireEvent.click(projectFilter)

    const visibleOption = await screen.findByRole("option", {
      name: /VISIBLE.*Visible project/,
    })
    expect(visibleOption.textContent).not.toContain(i18n.t("audit.archivedProject"))
    expect(
      await screen.findByRole("option", {
        name: new RegExp(
          `ARCHIVED.*Archived project.*${i18n.t("audit.archivedProject")}`,
        ),
      }),
    ).toBeTruthy()
    expect(screen.queryByRole("option", { name: /HIDDEN/ })).toBeNull()
  })

  it("clears the previous workspace rows while the next workspace logs load", async () => {
    let workspace = {
      slug: "acme",
      name: "Acme",
      can: { read_audit: true },
    }
    let resolveNorthwindLogs: (page: AuditLogList) => void = () => {}
    const northwindLogs = new Promise<AuditLogList>((resolve) => {
      resolveNorthwindLogs = resolve
    })
    const acmeRoleId = "00000000-0000-4000-8000-000000000104"
    const acmeLog: AuditLog = {
      id: "00000000-0000-4000-8000-000000000101",
      occurred_at: "2026-12-20T03:00:00Z",
      actor_type: "user",
      actor_id: "00000000-0000-4000-8000-000000000102",
      workspace_id: "00000000-0000-4000-8000-000000000103",
      project_id: null,
      resource_type: "role",
      resource_id: acmeRoleId,
      action: "update",
      changes: {},
      request_id: null,
      request_count: 1,
      ip: null,
      user_agent: null,
    }

    mocks.useCurrentWorkspace.mockImplementation(() => ({ workspace }))
    mocks.useProjects.mockReturnValue({
      data: { items: [] },
      isLoading: false,
      isError: false,
    })
    mocks.listWorkspaceAuditLogs.mockImplementation((slug: string) => slug === "acme"
      ? Promise.resolve({
          items: [acmeLog],
          names: { [acmeRoleId]: "Acme-only role" },
          next_cursor: null,
        })
      : northwindLogs)

    const queryClient = new QueryClient({
      defaultOptions: { queries: { gcTime: 0, retry: false } },
    })
    const renderAuditPage = () => (
      <I18nextProvider i18n={i18n}>
        <QueryClientProvider client={queryClient}>
          <AuditPage />
        </QueryClientProvider>
      </I18nextProvider>
    )
    const { rerender } = render(renderAuditPage())

    expect(await screen.findAllByText("Acme-only role")).toHaveLength(2)
    workspace = {
      slug: "northwind",
      name: "Northwind",
      can: { read_audit: true },
    }
    rerender(renderAuditPage())

    await waitFor(() => {
      expect(mocks.listWorkspaceAuditLogs).toHaveBeenLastCalledWith(
        "northwind",
        expect.any(Object),
        null,
      )
    })
    expect(screen.queryAllByText("Acme-only role")).toHaveLength(0)

    await act(async () => {
      resolveNorthwindLogs({ items: [], names: {}, next_cursor: null })
    })
  })
})
