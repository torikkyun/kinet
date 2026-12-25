import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { Project } from "@/api/endpoints/projects"
import { ProjectSettingsPage } from "@/features/workspaces/project-settings-page"
import { i18n } from "@/lib/i18n"

type MutationMock = {
  error: unknown
  isError: boolean
  isPending: boolean
  mutateAsync: ReturnType<typeof vi.fn>
  reset: ReturnType<typeof vi.fn>
}

const state = vi.hoisted(() => ({
  project: null as unknown,
  workspace: { slug: "acme", archived_at: null as string | null },
  update: {
    error: null as unknown,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  },
  archive: {
    error: null as unknown,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  },
  unarchive: {
    error: null as unknown,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  } as MutationMock,
}))

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn() },
}))

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({ workspace: state.workspace }),
}))

vi.mock("@/hooks/use-projects", () => ({
  useArchiveProject: () => state.archive,
  useAssignableRoles: vi.fn(),
  useProject: () => ({
    data: state.project,
    error: null,
    isError: false,
    refetch: vi.fn(),
  }),
  useProjectMembers: vi.fn(),
  useRemoveProjectOverride: vi.fn(),
  useUnarchiveProject: () => state.unarchive,
  useUpdateProject: () => state.update,
  useUpdateProjectMember: vi.fn(),
}))

afterEach(() => {
  cleanup()
  vi.mocked(toast.error).mockReset()
  vi.mocked(toast.success).mockReset()
})

const initialProject: Project = {
  can: { archive: false, read_audit: false, read_work_items: false, create_work_item: false, assign_work_item: false, read_deleted_work_items: false, read_states: false, create_state: false, update_state: false, delete_state: false, read_labels: false, create_label: false, update_label: false, delete_label: false, read_members: false, update: true, update_members: false },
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
  const current = state.project as Project | null
  const base = current?.id === initialProject.id ? current : initialProject
  state.project = { ...base, ...changes }
}

function archivedProject(changes: Partial<Project> = {}): Project {
  return {
    ...initialProject,
    ...changes,
    archived_at: "2026-12-21T03:00:00Z",
    can: {
      ...initialProject.can,
      archive: true,
      update: false,
      ...changes.can,
    },
    updated_at: "2026-12-21T03:00:00Z",
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function resetMutation(mutation: MutationMock) {
  mutation.error = null
  mutation.isError = false
  mutation.isPending = false
  mutation.mutateAsync.mockReset()
  mutation.reset.mockReset()
}

describe("ProjectSettingsPage form refresh (L3)", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    state.project = null
    state.workspace = { slug: "acme", archived_at: null }
    resetMutation(state.update)
    resetMutation(state.archive)
    resetMutation(state.unarchive)
    state.update.mutateAsync.mockImplementation(async () => state.project)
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

  it("links the invalid name and date inputs to their visible errors", () => {
    state.update.isError = true
    state.update.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [
        { loc: ["body", "name"], type: "value_error" },
        { loc: ["body", "start_date"], type: "value_error" },
      ],
    })
    renderSettings()

    const name = document.getElementById("project-settings-name") as HTMLInputElement
    expect(name.getAttribute("aria-describedby")).toBe("project-settings-name-error")
    expect(document.getElementById("project-settings-name-error")?.textContent).toBe(
      i18n.t("errors.VALIDATION_FAILED"),
    )

    const startDate = screen
      .getAllByRole("group", { name: i18n.t("projects.startDate") })
      .find((group) => group.getAttribute("data-slot") === "date-input")
    expect(startDate?.getAttribute("aria-describedby")).toBe("project-settings-start-date-error")
    expect(document.getElementById("project-settings-start-date-error")?.textContent).toBe(
      i18n.t("errors.VALIDATION_FAILED"),
    )
    const targetDate = screen
      .getAllByRole("group", { name: i18n.t("projects.targetDate") })
      .find((group) => group.getAttribute("data-slot") === "date-input")
    expect(targetDate?.getAttribute("aria-describedby")).toBeNull()
  })

  it("says the project is view-only when can.update is false and it is not archived", () => {
    changeProject({ can: { ...initialProject.can, update: false } })
    renderSettings()

    expect(
      screen.getByText(i18n.t("projectSettings.readOnlyDescription", { key: "WEB" })),
    ).not.toBeNull()
    expect(screen.queryByText(i18n.t("projectSettings.description", { key: "WEB" }))).toBeNull()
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
    state.project = null
    state.workspace = { slug: "acme", archived_at: null }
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

describe("ProjectSettingsPage archive card", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    state.project = null
    state.workspace = { slug: "acme", archived_at: null }
    resetMutation(state.update)
    resetMutation(state.archive)
    resetMutation(state.unarchive)
    state.update.mutateAsync.mockImplementation(async () => state.project)
    changeProject({})
  })

  it.each([
    ["active and cannot archive", {}, false, null],
    ["active and can archive", { archive: true }, false, "archive.archive"],
    ["archived and cannot archive", { archive: false }, true, null],
    ["archived and can archive", { archive: true }, true, "archive.unarchive"],
  ] as const)(
    "shows the archive action only for %s",
    (_label, can, archived, actionKey) => {
      changeProject({
        ...(archived ? { archived_at: "2026-12-21T03:00:00Z" } : {}),
        can: { ...initialProject.can, ...can, update: !archived },
      })
      renderSettings()

      if (actionKey) {
        expect(screen.getByRole("button", { name: i18n.t(actionKey) })).not.toBeNull()
        expect(screen.getByText(i18n.t("archive.projectCardTitle"))).not.toBeNull()
      } else {
        expect(screen.queryByText(i18n.t("archive.projectCardTitle"))).toBeNull()
        expect(screen.queryByRole("button", { name: i18n.t("archive.archive") })).toBeNull()
        expect(screen.queryByRole("button", { name: i18n.t("archive.unarchive") })).toBeNull()
      }
    },
  )

  it("asks for confirmation with the consequences and cancels without archiving", async () => {
    changeProject({ can: { ...initialProject.can, archive: true } })
    renderSettings()

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")

    expect(dialog.textContent).toContain(
      i18n.t("archive.confirmProjectTitle", { name: "Initial" }),
    )
    expect(dialog.textContent).toContain(i18n.t("archive.confirmProjectDescription"))
    expect(dialog.textContent).not.toContain(i18n.t("archive.unsavedDiscarded"))

    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.cancel") }))

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull())
    expect(state.archive.mutateAsync).not.toHaveBeenCalled()
    expect(toast.success).not.toHaveBeenCalled()
  })

  it("archives with unsaved changes, skips saving the draft and resets the form to saved values", async () => {
    changeProject({ can: { ...initialProject.can, archive: true } })
    state.archive.mutateAsync.mockImplementation(async () => {
      const updated = archivedProject()
      state.project = updated
      return updated
    })
    renderSettings()

    fireEvent.change(screen.getByLabelText(i18n.t("projects.name")), {
      target: { value: "Draft" },
    })
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: i18n.t("projectSettings.save") })
        .disabled,
    ).toBe(false)
    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    expect(dialog.textContent).toContain(i18n.t("archive.unsavedDiscarded"))

    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.archive") }))

    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("archive.projectArchivedToast", { name: "Initial" }),
      )
    })
    expect(state.update.mutateAsync).not.toHaveBeenCalled()
    await waitFor(() => {
      const input = screen.getByLabelText<HTMLInputElement>(i18n.t("projects.name"))
      expect(input.value).toBe("Initial")
      expect(input.disabled).toBe(true)
    })
    expect(screen.queryByRole("button", { name: i18n.t("projectSettings.save") })).toBeNull()
    expect(screen.queryByRole("alertdialog")).toBeNull()
    expect(screen.getByText(i18n.t("archive.projectCardTitle"))).not.toBeNull()
    expect(screen.getByRole("button", { name: i18n.t("archive.unarchive") })).not.toBeNull()
    expect(screen.getByRole("alert").textContent).toContain(
      i18n.t("archive.projectNoticeTitle"),
    )
  })

  it("sends one archive request when the confirm action is clicked twice", async () => {
    changeProject({ can: { ...initialProject.can, archive: true } })
    const pending = deferred<Project>()
    state.archive.mutateAsync.mockReturnValue(pending.promise)
    renderSettings()

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    const action = within(dialog).getByRole("button", { name: i18n.t("archive.archive") })
    fireEvent.click(action)
    fireEvent.click(action)

    expect(state.archive.mutateAsync).toHaveBeenCalledTimes(1)

    const updated = archivedProject()
    state.project = updated
    await act(async () => {
      pending.resolve(updated)
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("archive.projectArchivedToast", { name: "Initial" }),
      )
    })
    expect(state.archive.mutateAsync).toHaveBeenCalledTimes(1)
  })

  it("unarchives without confirmation, sends one request on double click and notes an archived workspace", async () => {
    state.project = archivedProject()
    state.workspace = { slug: "acme", archived_at: "2026-12-21T03:00:00Z" }
    const pending = deferred<Project>()
    state.unarchive.mutateAsync.mockReturnValue(pending.promise)
    const view = renderSettings()

    const button = screen.getByRole("button", { name: i18n.t("archive.unarchive") })
    expect(screen.queryByRole("alertdialog")).toBeNull()
    expect(screen.getByText(i18n.t("archive.projectUnarchiveWorkspaceArchived"))).not.toBeNull()
    fireEvent.click(button)
    fireEvent.click(button)

    expect(state.unarchive.mutateAsync).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole("alertdialog")).toBeNull()

    const active = {
      ...initialProject,
      can: { ...initialProject.can, archive: true, update: true },
      updated_at: "2026-12-22T03:00:00Z",
    }
    state.project = active
    state.workspace = { slug: "acme", archived_at: null }
    await act(async () => {
      pending.resolve(active)
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("archive.projectUnarchivedToast", { name: "Initial" }),
      )
    })
    view.rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)
    expect(state.unarchive.mutateAsync).toHaveBeenCalledTimes(1)
    expect(screen.queryByText(i18n.t("archive.projectUnarchiveWorkspaceArchived"))).toBeNull()
    await waitFor(() => {
      expect(
        screen.getByLabelText<HTMLInputElement>(i18n.t("projects.name")).disabled,
      ).toBe(false)
    })
  })

  it("shows a failed archive inside the open archive dialog", async () => {
    changeProject({ can: { ...initialProject.can, archive: true } })
    const error = new ApiError(500, "INTERNAL_ERROR")
    state.archive.mutateAsync.mockImplementation(async () => {
      state.archive.error = error
      state.archive.isError = true
      throw error
    })
    const view = renderSettings()

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.archive") }))

    await waitFor(() => expect(state.archive.mutateAsync).toHaveBeenCalledTimes(1))
    await act(async () => {
      await Promise.resolve()
    })
    view.rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)

    const openDialog = screen.getByRole("alertdialog")
    expect(within(openDialog).getByText(i18n.t("errors.INTERNAL_ERROR"))).not.toBeNull()
    expect(toast.success).not.toHaveBeenCalled()
  })

  it("drops the draft and closes the dialog when someone else archived first", async () => {
    changeProject({ can: { ...initialProject.can, archive: true } })
    const view = renderSettings()
    fireEvent.change(screen.getByLabelText(i18n.t("projects.name")), { target: { value: "Draft" } })
    // The hook refetches before the mutation rejects, so the page already has the archived version.
    state.archive.mutateAsync.mockImplementation(async () => {
      state.project = archivedProject({ name: "Renamed elsewhere" })
      view.rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)
      throw new ApiError(409, "ARCHIVED")
    })

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.archive") }))

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull())
    const input = screen.getByLabelText<HTMLInputElement>(i18n.t("projects.name"))
    expect(input.value).toBe("Renamed elsewhere")
    expect(input.disabled).toBe(true)
    expect(toast.error).toHaveBeenCalledWith(i18n.t("errors.ARCHIVED"))
    expect(toast.success).not.toHaveBeenCalled()
  })

  it("clears the failed save's field error when archive then returns ARCHIVED", async () => {
    changeProject({ can: { ...initialProject.can, archive: true } })
    // Like react-query, reset() clears the mutation's error.
    state.update.reset.mockImplementation(() => {
      state.update.isError = false
      state.update.error = null
    })
    const view = renderSettings()
    fireEvent.change(screen.getByLabelText(i18n.t("projects.name")), { target: { value: "Draft" } })
    state.update.isError = true
    state.update.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "name"], type: "value_error" }],
    })
    view.rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)
    expect(screen.getByLabelText(i18n.t("projects.name")).getAttribute("aria-invalid")).toBe("true")

    state.archive.mutateAsync.mockRejectedValue(new ApiError(409, "ARCHIVED"))
    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.archive") }))

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith(i18n.t("errors.ARCHIVED")))
    expect(state.update.reset).toHaveBeenCalled()
    view.rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)
    expect(screen.getByLabelText(i18n.t("projects.name")).getAttribute("aria-invalid")).toBeNull()
    expect(screen.queryByText(i18n.t("errors.VALIDATION_FAILED"))).toBeNull()
  })

  it("shows an unarchive error in the archive card", async () => {
    state.project = archivedProject()
    const error = new ApiError(409, "FORBIDDEN")
    state.unarchive.mutateAsync.mockImplementation(async () => {
      state.unarchive.error = error
      state.unarchive.isError = true
      throw error
    })
    const view = renderSettings()

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.unarchive") }))

    await waitFor(() => expect(state.unarchive.mutateAsync).toHaveBeenCalledTimes(1))
    await act(async () => {
      await Promise.resolve()
    })
    view.rerender(<ProjectSettingsPage workspaceSlug="acme" projectKey="WEB" />)

    expect(screen.queryByRole("alertdialog")).toBeNull()
    expect(screen.getByText(i18n.t("errors.FORBIDDEN"))).not.toBeNull()
    expect(toast.success).not.toHaveBeenCalled()
  })
})
