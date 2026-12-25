import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import type { Workspace } from "@/api/endpoints/workspaces"
import { GodWorkspacesPage } from "@/features/workspaces/god-workspaces-page"
import { useWorkspaces } from "@/hooks/use-workspaces"
import { i18n } from "@/lib/i18n"

const navigateMock = vi.hoisted(() => vi.fn())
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

const toastMock = vi.hoisted(() => ({ success: vi.fn() }))

vi.mock("sonner", () => ({ toast: toastMock }))

vi.mock("@tanstack/react-router", async () => {
  const { useSyncExternalStore } = await import("react")
  return {
  useNavigate: () => (options: Parameters<typeof routerStore.apply>[0] & object) => {
    navigateMock(options)
    routerStore.apply(options)
  },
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
      href={params?.workspaceSlug ? to.replace("$workspaceSlug", params.workspaceSlug) : to}
      className={className}
    >
      {children}
    </a>
  ),
  }
})

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

const NOW = "2026-12-20T03:00:00Z"

function workspace(slug: string, name: string, archivedAt: string | null = null): Workspace {
  const active = archivedAt === null

  return {
    archived_at: archivedAt,
    can: {
      archive: true,
      create_member: active,
      create_project: active,
      delete_member: true,
      manage_roles: active,
      read: true,
      read_audit: true,
      read_members: true,
      read_roles: true,
      update: active,
      update_member: active,
    },
    created_at: NOW,
    id: `id-${slug}`,
    name,
    slug,
    updated_at: NOW,
  }
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

function renderPage() {
  routerStore.search = {}
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <SharedWorkspaceList />
      <GodWorkspacesPage />
    </QueryClientProvider>,
  )
}

function SharedWorkspaceList() {
  const workspaces = useWorkspaces()

  return (
    <output data-testid="switcher-workspaces">
      {workspaces.data?.items.map((item) => item.name).join(", ")}
    </output>
  )
}

describe("GodWorkspacesPage", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    vi.stubEnv("VITE_API_URL", "")
  })

  it("creates a workspace, refreshes the list and links to the new workspace", async () => {
    const items = [
      workspace("existing", "Existing workspace"),
      workspace("archived", "Archived workspace", NOW),
    ]
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        const payload = JSON.parse(String(init.body)) as { name: string; slug: string }
        const created = workspace(payload.slug, payload.name)
        items.push(created)
        return jsonResponse(created, 201)
      }
      const url = String(input)
      const visibleItems = url.includes("include_archived=true")
        ? items
        : items.filter((item) => !item.archived_at)
      return jsonResponse({ items: [...visibleItems], next_cursor: null })
    })
    vi.stubGlobal("fetch", fetchMock)

    renderPage()
    const existingWorkspaceLink = await screen.findByRole("link", {
      name: "Existing workspace",
    })
    expect(existingWorkspaceLink.getAttribute("href")).toBe("/w/existing")
    expect(screen.queryByRole("link", { name: "Archived workspace" })).toBeNull()
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/workspaces?limit=200&include_archived=true",
      expect.any(Object),
    )
    fireEvent.click(screen.getByRole("button", { name: "Create workspace" }))
    fireEvent.change(screen.getByLabelText("Workspace name"), {
      target: { value: "Đà Lạt Operations" },
    })
    const slug = screen.getByLabelText("Slug") as HTMLInputElement
    expect(slug.value).toBe("da-lat-operations")
    fireEvent.change(slug, { target: { value: "dalat-ops" } })
    fireEvent.click(screen.getByRole("button", { name: "Create workspace" }))

    await waitFor(() => {
      expect(navigateMock).toHaveBeenCalledWith({
        to: "/w/$workspaceSlug",
        params: { workspaceSlug: "dalat-ops" },
      })
    })
    expect(toastMock.success).toHaveBeenCalledWith(
      i18n.t("godWorkspaces.createdTitle", { name: "Đà Lạt Operations" }),
    )
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/workspaces",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ name: "Đà Lạt Operations", slug: "dalat-ops" }),
      }),
    )
    await waitFor(() => {
      expect(screen.getByRole("link", { name: "Đà Lạt Operations" })).not.toBeNull()
      expect(screen.getByTestId("switcher-workspaces").textContent).toContain(
        "Đà Lạt Operations",
      )
    })
  })

  it("hides archived workspaces by default and shows them with status badges when toggled", async () => {
    const items = [
      workspace("existing", "Existing workspace"),
      workspace("archived", "Archived workspace", NOW),
    ]
    const fetchMock = vi.fn(async () =>
      jsonResponse({ items, next_cursor: null }),
    )
    vi.stubGlobal("fetch", fetchMock)

    renderPage()
    await screen.findByRole("link", { name: "Existing workspace" })
    expect(screen.queryByRole("link", { name: "Archived workspace" })).toBeNull()
    const toggle = screen.getByRole("switch", { name: i18n.t("archive.showArchived") })
    expect(toggle.getAttribute("aria-checked")).toBe("false")

    fireEvent.click(toggle)

    const archivedLink = await screen.findByRole("link", { name: "Archived workspace" })
    expect(archivedLink).not.toBeNull()
    expect(toggle.getAttribute("aria-checked")).toBe("true")
    const archivedRow = archivedLink.closest("tr")
    expect(archivedRow).not.toBeNull()
    expect(within(archivedRow!).getByText(i18n.t("godWorkspaces.archived"))).not.toBeNull()

    fireEvent.click(screen.getByRole("switch", { name: i18n.t("archive.showArchived") }))
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "Archived workspace" })).toBeNull()
    })
  })

  it("explains hidden archived workspaces instead of inviting a first workspace", async () => {
    const items = [workspace("archived", "Archived workspace", NOW)]
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ items, next_cursor: null })),
    )

    renderPage()
    await screen.findByText(i18n.t("archive.hiddenWorkspacesTitle"))
    expect(screen.getByText(i18n.t("archive.hiddenWorkspacesDescription"))).not.toBeNull()
    expect(screen.queryByText(i18n.t("godWorkspaces.emptyTitle"))).toBeNull()
    expect(
      screen.getAllByRole("button", { name: i18n.t("godWorkspaces.create") }),
    ).toHaveLength(1)

    fireEvent.click(screen.getByRole("switch", { name: i18n.t("archive.showArchived") }))

    expect(await screen.findByRole("link", { name: "Archived workspace" })).not.toBeNull()
    expect(screen.queryByText(i18n.t("archive.hiddenWorkspacesTitle"))).toBeNull()
  })

  it("invites creating the first workspace when none exist", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ items: [], next_cursor: null })),
    )

    renderPage()
    await screen.findByText(i18n.t("godWorkspaces.emptyTitle"))
    expect(screen.queryByText(i18n.t("archive.hiddenWorkspacesTitle"))).toBeNull()
    expect(
      screen.getAllByRole("button", { name: i18n.t("godWorkspaces.create") }),
    ).toHaveLength(1)
  })

  it("shows SLUG_TAKEN beside the slug field", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        return jsonResponse({ error: { code: "SLUG_TAKEN", params: null } }, 409)
      }
      return jsonResponse({ items: [workspace("existing", "Existing workspace")], next_cursor: null })
    })
    vi.stubGlobal("fetch", fetchMock)

    renderPage()
    await screen.findByRole("link", { name: "Existing workspace" })
    fireEvent.click(screen.getByRole("button", { name: "Create workspace" }))
    fireEvent.change(screen.getByLabelText("Workspace name"), {
      target: { value: "Taken workspace" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Create workspace" }))

    expect(await screen.findByText(i18n.t("errors.SLUG_TAKEN"))).not.toBeNull()
    expect(screen.getByLabelText("Slug").getAttribute("aria-invalid")).toBe("true")
    expect(screen.getByLabelText("Slug").getAttribute("aria-describedby")).toBe("workspace-slug-error")
    expect(document.getElementById("workspace-slug-error")?.textContent).toBe(
      i18n.t("errors.SLUG_TAKEN"),
    )
  })
})
