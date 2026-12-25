import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

import { ApiError } from "@/api/client"
import type { Workspace } from "@/api/endpoints/workspaces"
import { WorkspaceSettingsPage } from "@/features/workspaces/workspace-settings-page"
import { i18n } from "@/lib/i18n"

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn() },
}))

type MutationMock = {
  error: unknown
  isError: boolean
  isPending: boolean
  mutateAsync: ReturnType<typeof vi.fn>
  reset: ReturnType<typeof vi.fn>
}

const state = vi.hoisted(() => ({
  workspace: null as Workspace | null,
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

vi.mock("@tanstack/react-router", () => ({
  Link: ({
    children,
    to,
  }: {
    children: ReactNode
    to: string
  }) => <a href={to}>{children}</a>,
}))

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({
    workspace: state.workspace,
    workspaces: {
      data: state.workspace ? { items: [state.workspace] } : undefined,
      isError: false,
      refetch: vi.fn(),
    },
  }),
}))

vi.mock("@/features/workspaces/hooks/use-workspace-admin", () => ({
  useUpdateWorkspace: () => state.update,
  useArchiveWorkspace: () => state.archive,
  useUnarchiveWorkspace: () => state.unarchive,
}))

afterEach(() => {
  cleanup()
  vi.mocked(toast.error).mockReset()
  vi.mocked(toast.success).mockReset()
})

const NOW = "2026-12-20T03:00:00Z"

function workspace(
  can: Partial<Workspace["can"]> = {},
  archivedAt: string | null = null,
): Workspace {
  const active = archivedAt === null
  return {
    archived_at: archivedAt,
    can: {
      archive: false,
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
      ...can,
    },
    created_at: NOW,
    id: "workspace-id",
    name: "Acme",
    slug: "acme",
    updated_at: NOW,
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

describe("WorkspaceSettingsPage", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    state.workspace = workspace()
    resetMutation(state.update)
    resetMutation(state.archive)
    resetMutation(state.unarchive)
  })

  it("keeps the form read-only when can.update is false", () => {
    state.workspace = workspace({ update: false })
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect((screen.getByLabelText("Workspace name") as HTMLInputElement).readOnly).toBe(true)
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull()
    expect(screen.getByLabelText("Slug").getAttribute("readonly")).not.toBeNull()
    expect(screen.getByText(i18n.t("workspaceSettings.readOnlyDescription"))).not.toBeNull()
    expect(screen.queryByText("Update the workspace name. The slug cannot be changed.")).toBeNull()
  })

  it("keeps the update copy out of an archived workspace the user cannot update", () => {
    state.workspace = workspace({ update: false }, "2026-12-21T03:00:00Z")
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect(screen.queryByText(i18n.t("workspaceSettings.readOnlyDescription"))).toBeNull()
  })

  it("shows the workspace as not found when can.read is false", () => {
    state.workspace = workspace({ read: false })

    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect(screen.getByText(i18n.t("notFound.title"))).not.toBeNull()
    expect(screen.queryByLabelText("Workspace name")).toBeNull()
  })

  it("updates only the workspace name when can.update is true", async () => {
    state.workspace = workspace({ update: true })
    state.update.mutateAsync.mockImplementation(async ({ name }: { name: string }) => {
      const updated = { ...state.workspace!, name, updated_at: "2026-12-21T03:00:00Z" }
      state.workspace = updated
      return updated
    })
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    fireEvent.change(screen.getByLabelText("Workspace name"), {
      target: { value: "Acme North" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))

    expect(state.update.mutateAsync).toHaveBeenCalledWith({ name: "Acme North" })
    expect((screen.getByLabelText("Slug") as HTMLInputElement).value).toBe("acme")
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(i18n.t("workspaceSettings.saved"))
    })
  })

  it("hides the archive card when can.archive is false", () => {
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect(screen.queryByRole("button", { name: i18n.t("archive.archive") })).toBeNull()
    expect(screen.queryByText(i18n.t("archive.workspaceCardTitle"))).toBeNull()
  })

  it("hides the archive action for an archived workspace without can.archive", () => {
    state.workspace = workspace({ archive: false }, "2026-12-21T03:00:00Z")
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect(screen.queryByText(i18n.t("archive.workspaceCardTitle"))).toBeNull()
    expect(screen.queryByRole("button", { name: i18n.t("archive.unarchive") })).toBeNull()
    expect(screen.queryByRole("button", { name: i18n.t("archive.archive") })).toBeNull()
  })

  it("asks for confirmation with the consequences and cancels without archiving", async () => {
    state.workspace = workspace({ archive: true, update: true })
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect(screen.getByText(i18n.t("archive.workspaceCardTitle"))).not.toBeNull()
    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")

    expect(dialog.textContent).toContain(
      i18n.t("archive.confirmWorkspaceTitle", { name: "Acme" }),
    )
    expect(dialog.textContent).toContain(i18n.t("archive.confirmWorkspaceDescription"))
    expect(dialog.textContent).not.toContain(i18n.t("archive.unsavedDiscarded"))

    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.cancel") }))

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull())
    expect(state.archive.mutateAsync).not.toHaveBeenCalled()
    expect(toast.success).not.toHaveBeenCalled()
  })

  it("archives with unsaved changes, skips saving the draft and resets the form to saved values", async () => {
    state.workspace = workspace({ archive: true, update: true })
    state.archive.mutateAsync.mockImplementation(async () => {
      const updated = workspace({ archive: true }, "2026-12-21T03:00:00Z")
      state.workspace = updated
      return updated
    })
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    fireEvent.change(screen.getByLabelText("Workspace name"), {
      target: { value: "Acme North" },
    })
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: "Save changes" }).disabled,
    ).toBe(false)
    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    expect(dialog.textContent).toContain(i18n.t("archive.unsavedDiscarded"))

    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.archive") }))

    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("archive.workspaceArchivedToast", { name: "Acme" }),
      )
    })
    expect(state.update.mutateAsync).not.toHaveBeenCalled()
    await waitFor(() => {
      const input = screen.getByLabelText<HTMLInputElement>("Workspace name")
      expect(input.value).toBe("Acme")
      expect(input.readOnly).toBe(true)
    })
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull()
    expect(screen.queryByRole("alertdialog")).toBeNull()
    expect(screen.getByRole("button", { name: i18n.t("archive.unarchive") })).not.toBeNull()
  })

  it("clears the failed save's field error when archive then returns ARCHIVED", async () => {
    state.workspace = workspace({ archive: true, update: true })
    // Like react-query, reset() clears the mutation's error.
    state.update.reset.mockImplementation(() => {
      state.update.isError = false
      state.update.error = null
    })
    const view = render(<WorkspaceSettingsPage workspaceSlug="acme" />)
    fireEvent.change(screen.getByLabelText("Workspace name"), { target: { value: "Acme North" } })
    state.update.isError = true
    state.update.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "name"], type: "value_error" }],
    })
    view.rerender(<WorkspaceSettingsPage workspaceSlug="acme" />)
    expect(screen.getByLabelText("Workspace name").getAttribute("aria-invalid")).toBe("true")

    state.archive.mutateAsync.mockRejectedValue(new ApiError(409, "ARCHIVED"))
    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.archive") }))

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith(i18n.t("errors.ARCHIVED")))
    expect(state.update.reset).toHaveBeenCalled()
    view.rerender(<WorkspaceSettingsPage workspaceSlug="acme" />)
    expect(screen.getByLabelText("Workspace name").getAttribute("aria-invalid")).toBeNull()
    expect(screen.queryByText(i18n.t("errors.VALIDATION_FAILED"))).toBeNull()
  })

  it("sends one archive request when the confirm action is clicked twice", async () => {
    state.workspace = workspace({ archive: true, update: true })
    const pending = deferred<Workspace>()
    state.archive.mutateAsync.mockReturnValue(pending.promise)
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    const action = within(dialog).getByRole("button", { name: i18n.t("archive.archive") })
    fireEvent.click(action)
    fireEvent.click(action)

    expect(state.archive.mutateAsync).toHaveBeenCalledTimes(1)

    const archived = workspace({ archive: true }, "2026-12-21T03:00:00Z")
    state.workspace = archived
    await act(async () => {
      pending.resolve(archived)
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("archive.workspaceArchivedToast", { name: "Acme" }),
      )
    })
    expect(state.archive.mutateAsync).toHaveBeenCalledTimes(1)
  })

  it("unarchives without confirmation and sends one request on double click", async () => {
    state.workspace = workspace({ archive: true }, "2026-12-21T03:00:00Z")
    const pending = deferred<Workspace>()
    state.unarchive.mutateAsync.mockReturnValue(pending.promise)
    const view = render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    const button = screen.getByRole("button", { name: i18n.t("archive.unarchive") })
    expect(screen.queryByRole("alertdialog")).toBeNull()
    fireEvent.click(button)
    fireEvent.click(button)

    expect(state.unarchive.mutateAsync).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole("alertdialog")).toBeNull()

    const active = workspace({ archive: true, update: true })
    state.workspace = active
    await act(async () => {
      pending.resolve(active)
    })
    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("archive.workspaceUnarchivedToast", { name: "Acme" }),
      )
    })
    view.rerender(<WorkspaceSettingsPage workspaceSlug="acme" />)
    expect(state.unarchive.mutateAsync).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole("alertdialog")).toBeNull()
    await waitFor(() => {
      expect(screen.getByLabelText<HTMLInputElement>("Workspace name").disabled).toBe(false)
    })
    expect((screen.getByLabelText("Workspace name") as HTMLInputElement).value).toBe("Acme")
  })

  it("shows a failed archive inside the open archive dialog", async () => {
    state.workspace = workspace({ archive: true, update: true })
    const error = new ApiError(500, "INTERNAL_ERROR")
    state.archive.mutateAsync.mockImplementation(async () => {
      state.archive.error = error
      state.archive.isError = true
      throw error
    })
    const view = render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.archive") }))

    await waitFor(() => expect(state.archive.mutateAsync).toHaveBeenCalledTimes(1))
    await act(async () => {
      await Promise.resolve()
    })
    view.rerender(<WorkspaceSettingsPage workspaceSlug="acme" />)

    const openDialog = screen.getByRole("alertdialog")
    expect(within(openDialog).getByText(i18n.t("errors.INTERNAL_ERROR"))).not.toBeNull()
    expect(toast.success).not.toHaveBeenCalled()
  })

  it("drops the draft and closes the dialog when someone else archived first", async () => {
    state.workspace = workspace({ archive: true, update: true })
    const view = render(<WorkspaceSettingsPage workspaceSlug="acme" />)
    fireEvent.change(screen.getByLabelText("Workspace name"), { target: { value: "Draft" } })
    // The hook refetches before the mutation rejects, so the page already has the archived version.
    state.archive.mutateAsync.mockImplementation(async () => {
      state.workspace = {
        ...workspace({ archive: true }, "2026-12-21T03:00:00Z"),
        name: "Renamed elsewhere",
        updated_at: "2026-12-21T03:00:00Z",
      }
      view.rerender(<WorkspaceSettingsPage workspaceSlug="acme" />)
      throw new ApiError(409, "ARCHIVED")
    })

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.archive") }))
    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("archive.archive") }))

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull())
    const input = screen.getByLabelText<HTMLInputElement>("Workspace name")
    expect(input.value).toBe("Renamed elsewhere")
    expect(input.readOnly).toBe(true)
    expect(toast.error).toHaveBeenCalledWith(i18n.t("errors.ARCHIVED"))
    expect(toast.success).not.toHaveBeenCalled()
  })

  it("shows an unarchive error in the archive card", async () => {
    state.workspace = workspace({ archive: true }, "2026-12-21T03:00:00Z")
    const error = new ApiError(409, "FORBIDDEN")
    state.unarchive.mutateAsync.mockImplementation(async () => {
      state.unarchive.error = error
      state.unarchive.isError = true
      throw error
    })
    const view = render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    fireEvent.click(screen.getByRole("button", { name: i18n.t("archive.unarchive") }))

    await waitFor(() => expect(state.unarchive.mutateAsync).toHaveBeenCalledTimes(1))
    await act(async () => {
      await Promise.resolve()
    })
    view.rerender(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect(screen.queryByRole("alertdialog")).toBeNull()
    expect(screen.getByText(i18n.t("errors.FORBIDDEN"))).not.toBeNull()
    expect(toast.success).not.toHaveBeenCalled()
  })
})
