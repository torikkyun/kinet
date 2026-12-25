import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import type { Project } from "@/api/endpoints/projects"
import { ProjectsPage } from "@/features/workspaces/projects-page"
import { i18n } from "@/lib/i18n"

const workspaceState = vi.hoisted(() => ({
  workspace: null as Record<string, unknown> | null,
}))

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({ workspace: workspaceState.workspace }),
}))

// Minimal URL store: navigate writes the search that the page reads back.
const routerStore = vi.hoisted(() => {
  const listeners = new Set<() => void>()
  return {
    search: {} as Record<string, unknown>,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    apply(options: { search?: (previous: Record<string, unknown>) => Record<string, unknown> }) {
      if (!options.search) return
      routerStore.search = options.search(routerStore.search)
      for (const listener of listeners) listener()
    },
  }
})

vi.mock("@tanstack/react-router", async () => {
  const { useSyncExternalStore } = await import("react")
  return {
  useNavigate: () => routerStore.apply,
  useSearch: () => useSyncExternalStore(routerStore.subscribe, () => routerStore.search),
  Link: ({
    children,
    to,
    params,
    className,
  }: {
    children: ReactNode
    to: string
    params?: Record<string, string>
    className?: string
  }) => (
    <a
      href={to.replace("$workspaceSlug", params?.workspaceSlug ?? "").replace(
        "$projectKey",
        params?.projectKey ?? "",
      )}
      className={className}
    >
      {children}
    </a>
  ),
  }
})

const NOW = "2026-12-20T03:00:00Z"

function project(name: string, archivedAt: string | null = null): Project {
  const archived = archivedAt !== null
  const key = name.toUpperCase().replace(/\s+/g, "_")
  return {
    archived_at: archivedAt,
    can: {
      archive: !archived,
      read_audit: false,
      read_work_items: false,
      create_work_item: false,
      assign_work_item: false,
      read_deleted_work_items: false,
      read_states: false,
      create_state: false,
      update_state: false,
      delete_state: false,
      read_labels: false,
      create_label: false,
      update_label: false,
      delete_label: false,
      read_members: false,
      update: !archived,
      update_members: false,
    },
    created_at: NOW,
    description: `${name} description`,
    id: `id-${key}`,
    key,
    name,
    start_date: "2026-12-01",
    target_date: "2026-12-31",
    updated_at: NOW,
    workspace_id: "workspace-id",
  }
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

function installFetch(activeItems: Project[], allItems: Project[]) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    const items = url.includes("include_archived=true") ? allItems : activeItems
    return jsonResponse({ items, next_cursor: null })
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ProjectsPage />
    </QueryClientProvider>,
  )
}

describe("ProjectsPage archived filter", () => {
  it("keeps one titled busy loading block until archived projects are checked", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) =>
      String(input).includes("include_archived=true")
        ? new Promise<Response>(() => {})
        : jsonResponse({ items: [], next_cursor: null }),
    )
    vi.stubGlobal("fetch", fetchMock)
    const { container } = renderPage()
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("include_archived=true"), expect.anything()),
    )

    expect(container.querySelector('[aria-busy="true"]')).not.toBeNull()
    expect(container.querySelectorAll('[data-slot="skeleton"]')).toHaveLength(1)
    expect(screen.queryByText(i18n.t("archive.hiddenProjectsTitle"))).toBeNull()
  })

  beforeEach(() => {
    routerStore.search = {}
    i18n.changeLanguage("en")
    vi.stubEnv("VITE_API_URL", "")
    workspaceState.workspace = {
      archived_at: null,
      can: {
        archive: true,
        create_member: true,
        create_project: true,
        delete_member: true,
        manage_roles: true,
        read: true,
        read_audit: true,
        read_members: true,
        read_roles: true,
        update: true,
        update_member: true,
      },
      created_at: NOW,
      id: "workspace-id",
      name: "Acme",
      slug: "acme",
      updated_at: NOW,
    }
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it("keeps archived projects hidden by default and fetches them only after toggling", async () => {
    const active = project("Active project")
    const archived = project("Archived project", NOW)
    const fetchMock = installFetch([active], [active, archived])

    renderPage()
    await screen.findByRole("link", { name: "Active project" })
    expect(screen.queryByRole("link", { name: "Archived project" })).toBeNull()

    const toggle = screen.getByRole("switch", { name: i18n.t("archive.showArchived") })
    expect(toggle.getAttribute("aria-checked")).toBe("false")
    expect(
      fetchMock.mock.calls.some(([input]) =>
        String(input).includes("include_archived=true"),
      ),
    ).toBe(false)
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/workspaces/acme/projects?limit=200",
      expect.any(Object),
    )

    fireEvent.click(toggle)

    const archivedLink = await screen.findByRole("link", { name: "Archived project" })
    expect(
      screen
        .getByRole("switch", { name: i18n.t("archive.showArchived") })
        .getAttribute("aria-checked"),
    ).toBe("true")
    expect(screen.getByRole("link", { name: "Active project" })).not.toBeNull()
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/workspaces/acme/projects?limit=200&include_archived=true",
      expect.any(Object),
    )
    const archivedCard = archivedLink.closest("li")
    const activeCard = screen.getByRole("link", { name: "Active project" }).closest("li")
    expect(within(archivedCard!).getByText(i18n.t("archive.archivedBadge"))).not.toBeNull()
    expect(within(activeCard!).queryByText(i18n.t("archive.archivedBadge"))).toBeNull()

    fireEvent.click(screen.getByRole("switch", { name: i18n.t("archive.showArchived") }))
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "Archived project" })).toBeNull()
    })
    expect(screen.getByRole("link", { name: "Active project" })).not.toBeNull()
  })

  it("explains hidden archived projects instead of inviting a first project", async () => {
    const archived = project("Archived project", NOW)
    installFetch([], [archived])

    renderPage()

    await screen.findByText(i18n.t("archive.hiddenProjectsTitle"))
    expect(screen.getByText(i18n.t("archive.hiddenProjectsDescription"))).not.toBeNull()
    expect(screen.queryByText(i18n.t("projects.emptyTitle"))).toBeNull()
    expect(screen.queryByText(i18n.t("projects.emptyCanCreate"))).toBeNull()
    expect(screen.getAllByRole("button", { name: i18n.t("projects.create") })).toHaveLength(1)

    fireEvent.click(screen.getByRole("switch", { name: i18n.t("archive.showArchived") }))

    const archivedLink = await screen.findByRole("link", { name: "Archived project" })
    expect(archivedLink).not.toBeNull()
    expect(within(archivedLink.closest("li")!).getByText(i18n.t("archive.archivedBadge"))).not.toBeNull()
    expect(screen.queryByText(i18n.t("archive.hiddenProjectsTitle"))).toBeNull()
  })

  it("invites creating the first project when no projects exist in either mode", async () => {
    installFetch([], [])

    renderPage()

    await screen.findByText(i18n.t("projects.emptyTitle"))
    expect(screen.getByText(i18n.t("projects.emptyCanCreate"))).not.toBeNull()
    expect(screen.queryByText(i18n.t("archive.hiddenProjectsTitle"))).toBeNull()
    expect(screen.getAllByRole("button", { name: i18n.t("projects.create") })).toHaveLength(1)
  })

  it("shows the no-access message without create controls when the user cannot create projects", async () => {
    workspaceState.workspace = {
      ...workspaceState.workspace,
      can: {
        ...(workspaceState.workspace?.can as Record<string, boolean>),
        create_project: false,
      },
    }
    installFetch([], [])

    renderPage()

    await screen.findByText(i18n.t("projects.emptyNoCreate"))
    expect(screen.queryByRole("button", { name: i18n.t("projects.create") })).toBeNull()
    expect(screen.queryByText(i18n.t("projects.emptyCanCreate"))).toBeNull()
  })
})
