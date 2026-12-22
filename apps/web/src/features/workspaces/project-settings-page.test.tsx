import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({ project: null as unknown }))

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({ workspace: { slug: "acme" } }),
}))

vi.mock("@/hooks/use-projects", () => ({
  useAssignableRoles: vi.fn(),
  useProject: () => ({
    data: state.project,
    error: null,
    isError: false,
    refetch: vi.fn(),
  }),
  useProjectMembers: vi.fn(),
  useRemoveProjectOverride: vi.fn(),
  useUpdateProject: () => ({
    error: null,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(async () => state.project),
    reset: vi.fn(),
  }),
  useUpdateProjectMember: vi.fn(),
}))

import type { Project } from "@/api/endpoints/projects"
import { ProjectSettingsPage } from "@/features/workspaces/project-settings-page"
import { i18n } from "@/lib/i18n"

afterEach(cleanup)

const initialProject: Project = {
  can: { archive: false, read_audit: false, read_members: false, update: true, update_members: false },
  created_at: "2026-01-01T00:00:00Z",
  description: "Initial description",
  id: "project-id",
  key: "WEB",
  name: "Initial",
  start_date: "2026-01-01",
  target_date: "2026-02-01",
  updated_at: "2026-01-01T00:00:00Z",
  workspace_id: "workspace-id",
}

function renderSettings() {
  return render(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)
}

function changeProject(changes: Partial<Project>) {
  state.project = { ...initialProject, ...changes }
}

describe("ProjectSettingsPage form refresh (L3)", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    changeProject({})
  })

  it("preserves a draft when the same project version is refetched", async () => {
    const { rerender } = renderSettings()
    fireEvent.change(screen.getByLabelText(i18n.t("projects.name")), {
      target: { value: "Draft" },
    })

    changeProject({ name: "Refetched name" })
    rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)

    await waitFor(() =>
      expect(screen.getByLabelText<HTMLInputElement>(i18n.t("projects.name")).value).toBe(
        "Draft",
      ),
    )
  })

  it("refreshes a clean form when the project version changes", async () => {
    const { rerender } = renderSettings()
    changeProject({ name: "Updated name", updated_at: "2026-01-02T00:00:00Z" })
    rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)

    await waitFor(() =>
      expect(screen.getByLabelText<HTMLInputElement>(i18n.t("projects.name")).value).toBe(
        "Updated name",
      ),
    )
  })

  it("preserves a draft when the project version changes", async () => {
    const { rerender } = renderSettings()
    fireEvent.change(screen.getByLabelText(i18n.t("projects.name")), {
      target: { value: "Draft" },
    })

    changeProject({ name: "Updated name", updated_at: "2026-01-02T00:00:00Z" })
    rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)

    await waitFor(() =>
      expect(screen.getByLabelText<HTMLInputElement>(i18n.t("projects.name")).value).toBe(
        "Draft",
      ),
    )
  })

  it("names each date input and focuses its first segment from the label", () => {
    renderSettings()

    for (const labelText of [i18n.t("projects.startDate"), i18n.t("projects.targetDate")]) {
      const dateInput = screen
        .getAllByRole("group", { name: labelText })
        .find((group) => group.getAttribute("data-slot") === "date-input")

      if (!dateInput) throw new Error(`Missing accessible date input: ${labelText}`)
      const firstSegment = within(dateInput).getAllByRole("spinbutton")[0]
      fireEvent.click(screen.getByText(labelText))
      expect(document.activeElement).toBe(firstSegment)
    }
  })
})

describe("ProjectSettingsPage archive notice", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    changeProject({})
  })

  it("shows a read-only notice when the project is archived", () => {
    changeProject({ archived_at: "2026-12-21T03:00:00Z" })
    renderSettings()

    const alert = screen.getByRole("alert")
    expect(alert.textContent).toContain(i18n.t("archive.projectNoticeTitle"))
    expect(alert.textContent).toContain(i18n.t("archive.projectNoticeDescription"))
  })

  it("shows no project notice for an active project", () => {
    renderSettings()

    expect(screen.queryByRole("alert")).toBeNull()
  })
})
