import { useState, type PropsWithChildren } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

vi.mock("@/hooks/use-mobile", () => ({
  useIsMobile: () => false,
}))

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}))

import type { AuditLog, AuditLogList } from "@/api/endpoints/audit"
import { AuditLogView } from "@/features/audit/components/audit-log-view"
import type { AuditDataSource } from "@/features/audit/hooks/use-audit"
import {
  auditDatePresetRange,
  auditFiltersFromSearch,
  type AuditSearch,
} from "@/features/audit/audit-utils"
import { formatDateTime } from "@/lib/format-date"
import { i18n } from "@/lib/i18n"

afterEach(cleanup)

const record: AuditLog = {
  id: "00000000-0000-4000-8000-000000000001",
  occurred_at: "2026-12-20T03:00:00Z",
  actor_type: "user",
  actor_id: "00000000-0000-4000-8000-000000000002",
  workspace_id: "00000000-0000-4000-8000-000000000003",
  project_id: null,
  resource_type: "workspace_membership",
  resource_id: "00000000-0000-4000-8000-000000000004",
  action: "update",
  changes: {},
  request_id: null,
  request_count: 1,
  ip: null,
  user_agent: null,
}

function createWrapper({ children }: PropsWithChildren) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { gcTime: 0, retry: false } },
  })
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
}

function AuditHarness({
  source,
  projects = [],
}: {
  source: AuditDataSource
  projects?: { id: string; key: string; name: string; archived?: boolean }[]
}) {
  const [search, setSearch] = useState<AuditSearch>({})
  return (
    <AuditLogView
      scopeKey="workspace:acme"
      description=""
      projects={projects}
      exportScope="acme"
      source={source}
      search={search}
      updateSearch={(patch) => setSearch((current) => ({ ...current, ...patch }))}
      clearFilters={() => setSearch({})}
    />
  )
}

describe("AuditLogView filtering", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    void i18n.changeLanguage("en")
  })

  afterEach(() => {
    void i18n.changeLanguage("vi")
  })

  it("keeps the resource filter focused while the filtered page loads", async () => {
    let resolveFiltered: (page: AuditLogList) => void = () => {}
    const filteredPage = new Promise<AuditLogList>((resolve) => {
      resolveFiltered = resolve
    })
    const source: AuditDataSource = {
      listLogs: vi.fn((filters) => filters.resource_type
        ? filteredPage
        : Promise.resolve({ items: [record], names: {}, next_cursor: null })),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    const resourceFilter = await screen.findByRole("combobox", { name: "Resource type" })

    fireEvent.click(resourceFilter)
    const projectOption = await screen.findByRole("option", { name: "Project" })
    fireEvent.keyDown(projectOption, { key: "Enter" })

    await waitFor(() => {
      expect(source.listLogs).toHaveBeenLastCalledWith(
        expect.objectContaining({ resource_type: "project" }),
        null,
      )
    })
    const auditLists = [...document.querySelectorAll("[data-audit-list]")]
    expect(auditLists).toHaveLength(2)
    expect(auditLists.every((list) => list.getAttribute("aria-busy") === "true")).toBe(true)
    expect(auditLists.every((list) => list.closest(".opacity-60") !== null)).toBe(true)
    expect(resourceFilter.isConnected).toBe(true)
    expect(document.activeElement).toBe(resourceFilter)

    await act(async () => {
      resolveFiltered({ items: [record], names: {}, next_cursor: null })
    })
    await waitFor(() => {
      expect(auditLists.every((list) => list.getAttribute("aria-busy") === "false")).toBe(true)
      expect(auditLists.every((list) => list.closest(".opacity-60") === null)).toBe(true)
    })
  })

  it("uses a settings icon instead of initials for system actors", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({
        items: [{ ...record, actor_type: "system", actor_id: null }],
        names: {},
        next_cursor: null,
      }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    const systemActors = await screen.findAllByText("System", { exact: true })
    expect(systemActors).toHaveLength(2)
    for (const systemActor of systemActors) {
      const fallback = systemActor.parentElement?.querySelector('[data-slot="avatar-fallback"]')
      expect(fallback?.querySelector("svg")).not.toBeNull()
      expect(fallback?.textContent).toBe("")
    }
  })

  it("localizes boolean and user status values in the diff", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({
        items: [{
          ...record,
          request_id: "single-request",
          request_count: 1,
          resource_type: "user",
          action: "update",
          changes: {
            is_godmode: { before: false, after: true },
            use_tls: { before: null, after: true },
            status: { before: "active", after: "disabled" },
          },
        }],
        names: {},
        next_cursor: null,
      }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    fireEvent.click((await screen.findAllByRole("button", { name: /View details/ }))[0])

    expect(await screen.findByText("No")).toBeTruthy()
    expect(screen.getAllByText("Yes")).toHaveLength(2)
    expect(screen.getByText("Active")).toBeTruthy()
    expect(screen.getByText("Disabled")).toBeTruthy()
    expect(screen.queryByRole("button", { name: "View entire group" })).toBeNull()
  })

  it("filters to the whole request group from a record sheet", async () => {
    const groupedRecord = {
      ...record,
      request_id: "request-group",
      request_count: 2,
    }
    const secondRecord = { ...groupedRecord, id: "00000000-0000-4000-8000-000000000005" }
    const source: AuditDataSource = {
      listLogs: vi.fn(async (filters) => ({
        items: filters.request_id ? [groupedRecord, secondRecord] : [groupedRecord],
        names: {},
        next_cursor: null,
      })),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    fireEvent.click((await screen.findAllByRole("button", { name: "2 changes together" }))[0])
    fireEvent.click((await screen.findAllByRole("button", { name: /View details/ }))[0])

    expect(await screen.findByText(/one of 2 changes in the same save/)).toBeTruthy()
    expect(await screen.findByRole("dialog")).toBeTruthy()
    fireEvent.click(screen.getByRole("button", { name: "View entire group" }))

    await waitFor(() => {
      expect(source.listLogs).toHaveBeenLastCalledWith(
        expect.objectContaining({ request_id: "request-group" }),
        null,
      )
      expect(screen.queryByRole("dialog")).toBeNull()
    })
  })

  it("opens and closes a request group when its row is clicked (review 8)", async () => {
    const groupedRecord = { ...record, request_id: "request-group", request_count: 2 }
    const secondRecord = { ...groupedRecord, id: "00000000-0000-4000-8000-000000000005" }
    const source: AuditDataSource = {
      listLogs: vi.fn(async () => ({ items: [groupedRecord, secondRecord], names: {}, next_cursor: null })),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    const toggle = (await screen.findAllByRole("button", { name: "2 changes together" }))[0]
    const row = toggle.closest("tr") as HTMLElement

    fireEvent.click(row)
    expect(toggle.getAttribute("aria-expanded")).toBe("true")
    fireEvent.click(row)
    expect(toggle.getAttribute("aria-expanded")).toBe("false")
  })

  it("keeps an expanded request group open when its panel is clicked on mobile (review 2 round, item 3)", async () => {
    const groupedRecord = { ...record, request_id: "request-group", request_count: 2 }
    const secondRecord = { ...groupedRecord, id: "00000000-0000-4000-8000-000000000005" }
    const source: AuditDataSource = {
      listLogs: vi.fn(async () => ({ items: [groupedRecord, secondRecord], names: {}, next_cursor: null })),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    const list = await waitFor(() => {
      const element = document.querySelector<HTMLElement>("ul[data-audit-list]")
      if (!element) throw new Error("mobile list not rendered yet")
      return element
    })
    const toggle = within(list).getAllByRole("button", { name: "2 changes together" })[0]

    fireEvent.click(toggle)
    expect(toggle.getAttribute("aria-expanded")).toBe("true")
    fireEvent.click(within(list).getByText(/^One save at/))
    expect(toggle.getAttribute("aria-expanded")).toBe("true")
  })

  it("labels archived projects in the project filter", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({ items: [], names: {}, next_cursor: null }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(
      <AuditHarness
        source={source}
        projects={[{
          id: "00000000-0000-4000-8000-000000000006",
          key: "ARCH",
          name: "Archived project",
          archived: true,
        }]}
      />,
      { wrapper: createWrapper },
    )
    fireEvent.click(await screen.findByRole("combobox", { name: "Project" }))

    expect(await screen.findByRole("option", {
      name: "ARCH Archived project (Archived)",
    })).toBeTruthy()
  })

  it("expands long diff values and copies the request ID", async () => {
    const requestId = "request-id-to-copy"
    const longValue = "Long description ".repeat(20).trimEnd()
    const source: AuditDataSource = {
      listLogs: async () => ({
        items: [{
          ...record,
          request_id: requestId,
          changes: { description: { before: "Short value", after: longValue } },
        }],
        names: {},
        next_cursor: null,
      }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }
    const clipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, "clipboard")
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    })

    try {
      render(<AuditHarness source={source} />, { wrapper: createWrapper })
      fireEvent.click((await screen.findAllByRole("button", { name: /View details/ }))[0])

      const dialog = await screen.findByRole("dialog")
      const diffValue = await within(dialog).findByText(longValue)
      expect(diffValue.className).toContain("line-clamp-4")
      expect(diffValue.parentElement?.className).toContain("flex-col")
      expect(within(dialog).getByRole("button", { name: "Show more" }).parentElement).toBe(
        diffValue.parentElement,
      )
      fireEvent.click(within(dialog).getByRole("button", { name: "Show more" }))
      expect(diffValue.className).not.toContain("line-clamp-4")

      fireEvent.click(within(dialog).getByRole("button", { name: "Copy" }))
      await waitFor(() => expect(writeText).toHaveBeenCalledWith(requestId))
      expect(toast.success).toHaveBeenCalledWith("Request ID copied")
    } finally {
      if (clipboardDescriptor) {
        Object.defineProperty(navigator, "clipboard", clipboardDescriptor)
      } else {
        Reflect.deleteProperty(navigator, "clipboard")
      }
    }
  })

  it("formats ISO timestamp fields ending in _at and keeps other values as text", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({
        items: [{
          ...record,
          request_id: "timestamp-request",
          resource_type: "workspace",
          action: "update",
          changes: {
            archived_at: { before: null, after: "2026-12-21T03:00:00Z" },
            expires_at: { before: null, after: "not a date" },
            name: { before: "Acme", after: "2026-12-21T03:00:00Z" },
          },
        }],
        names: {},
        next_cursor: null,
      }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }
    const formatted = formatDateTime("2026-12-21T03:00:00Z", i18n.language, { seconds: true }) ?? ""

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    fireEvent.click((await screen.findAllByRole("button", { name: /View details/ }))[0])

    const dialog = await screen.findByRole("dialog")
    expect(await within(dialog).findByText(formatted)).not.toBeNull()
    expect(within(dialog).getByText("not a date")).not.toBeNull()
    expect(within(dialog).getByText("2026-12-21T03:00:00Z")).not.toBeNull()
  })

  it("shows user-typed prototype names as text and resolves only _id fields", async () => {
    const roleId = "00000000-0000-4000-8000-000000000009"
    const source: AuditDataSource = {
      listLogs: async () => ({
        items: [{
          ...record,
          request_id: "prototype-request",
          resource_type: "project",
          action: "update",
          changes: {
            description: { before: null, after: "constructor" },
            name: { before: null, after: "__proto__" },
            role_id: { before: null, after: roleId },
          },
        }],
        names: { [roleId]: "Editors" },
        next_cursor: null,
      }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    fireEvent.click((await screen.findAllByRole("button", { name: /View details/ }))[0])

    const dialog = await screen.findByRole("dialog")
    expect(await within(dialog).findByText("constructor")).not.toBeNull()
    expect(within(dialog).getByText("__proto__")).not.toBeNull()
    expect(within(dialog).getByText("Editors")).not.toBeNull()
  })

  it("separates the mobile item's metadata with spacing, not dots", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({ items: [record], names: {}, next_cursor: null }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    const row = (await waitFor(() => {
      const found = document.querySelector("li[data-audit-row]")
      if (!found) throw new Error("no audit row yet")
      return found
    })) as HTMLElement
    const dots = [...row.querySelectorAll("span[aria-hidden]")].filter(
      (dot) => dot.textContent === "·",
    )

    expect(dots).toHaveLength(0)
  })

  it("shows the project filter while a workspace's projects load and keeps it disabled", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({ items: [], names: {}, next_cursor: null }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }
    const { container } = render(
      <AuditLogView
        scopeKey="godmode:workspace:acme"
        description=""
        projects={[]}
        projectsLoading
        source={source}
        search={{ scope: "workspace:acme" }}
        updateSearch={() => {}}
        clearFilters={() => {}}
        scopeFilter={<div>Scope filter</div>}
        exportScope="acme"
      />,
      { wrapper: createWrapper },
    )

    const project = await screen.findByRole("combobox", { name: "Project" })
    expect(project.hasAttribute("disabled")).toBe(true)
    expect(container.querySelector('[class*="xl:grid-cols-6"]')).not.toBeNull()
  })

  it("keeps the project filter disabled but visible when a workspace has no projects", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({ items: [], names: {}, next_cursor: null }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }
    render(
      <AuditLogView
        scopeKey="godmode:workspace:acme"
        description=""
        projects={[]}
        source={source}
        search={{ scope: "workspace:acme" }}
        updateSearch={() => {}}
        clearFilters={() => {}}
        scopeFilter={<div>Scope filter</div>}
        exportScope="acme"
      />,
      { wrapper: createWrapper },
    )

    expect((await screen.findByRole("combobox", { name: "Project" })).hasAttribute("disabled")).toBe(true)
  })

  it("hides the project filter for the all and instance scopes", () => {
    const source: AuditDataSource = {
      listLogs: async () => ({ items: [], names: {}, next_cursor: null }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }
    render(
      <AuditLogView
        scopeKey="godmode:all"
        description=""
        projects={[{ id: "p1", key: "WEB", name: "Web" }]}
        source={source}
        search={{}}
        updateSearch={() => {}}
        clearFilters={() => {}}
        scopeFilter={<div>Scope filter</div>}
        exportScope="instance"
      />,
      { wrapper: createWrapper },
    )

    expect(screen.queryByRole("combobox", { name: "Project" })).toBeNull()
  })

  it("shows an end-of-list status when there is no next cursor", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({ items: [record], names: {}, next_cursor: null }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })

    const endOfList = await screen.findByText("All records shown.")
    expect(endOfList.getAttribute("role")).toBe("status")
  })

  it("applies each date preset to the audit API filters", async () => {
    const source: AuditDataSource = {
      listLogs: vi.fn(async () => ({ items: [record], names: {}, next_cursor: null })),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }
    const now = new Date()
    const presets = [
      ["today", "Today"],
      ["last7Days", "Last 7 days"],
      ["last30Days", "Last 30 days"],
    ] as const

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    const dateTrigger = await screen.findByLabelText("Date range", { selector: "button" })

    for (const [preset, label] of presets) {
      if (dateTrigger.getAttribute("aria-expanded") !== "true") {
        fireEvent.click(dateTrigger)
      }
      fireEvent.click(await screen.findByRole("button", { name: label }))

      await waitFor(() => {
        expect(source.listLogs).toHaveBeenLastCalledWith(
          auditFiltersFromSearch(auditDatePresetRange(preset, now)),
          null,
        )
      })
    }
  })
})

describe("AuditLogView filter controls", () => {
  beforeEach(() => {
    void i18n.changeLanguage("en")
  })

  afterEach(() => {
    void i18n.changeLanguage("vi")
  })

  it("clears a request ID from its own field", async () => {
    const source: AuditDataSource = {
      listLogs: async () => ({ items: [], names: {}, next_cursor: null }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(<AuditHarness source={source} />, { wrapper: createWrapper })
    const input = await screen.findByLabelText("Request ID")
    fireEvent.change(input, { target: { value: "req-123" } })
    fireEvent.keyDown(input, { key: "Enter" })

    fireEvent.click(await screen.findByRole("button", { name: "Clear request ID" }))

    expect((screen.getByLabelText("Request ID") as HTMLInputElement).value).toBe("")
    expect(screen.queryByRole("button", { name: "Clear request ID" })).toBeNull()
  })

  it("lets the project filter be cleared when the URL names a project that is not listed", async () => {
    const updateSearch = vi.fn()
    const source: AuditDataSource = {
      listLogs: async () => ({ items: [], names: {}, next_cursor: null }),
      listActors: async () => [],
      exportLogs: async () => new Blob(),
    }

    render(
      <AuditLogView
        scopeKey="workspace:acme"
        description=""
        projects={[]}
        exportScope="acme"
        source={source}
        search={{ project: "GONE" }}
        updateSearch={updateSearch}
        clearFilters={() => {}}
      />,
      { wrapper: createWrapper },
    )
    const trigger = await screen.findByRole("combobox", { name: "Project" })
    expect((trigger as HTMLButtonElement).disabled).toBe(false)

    fireEvent.click(trigger)
    fireEvent.click(await screen.findByRole("option", { name: i18n.t("audit.allProjects") }))

    expect(updateSearch).toHaveBeenCalledWith({ project: undefined })
  })
})
