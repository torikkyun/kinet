import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

import type { Workspace } from "@/api/endpoints/workspaces"
import { WorkspaceSettingsPage } from "@/features/workspaces/workspace-settings-page"
import { i18n } from "@/lib/i18n"

vi.mock("sonner", () => ({
  toast: { success: vi.fn() },
}))

const state = vi.hoisted(() => ({
  workspace: null as Workspace | null,
  update: {
    error: null as unknown,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  },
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
}))

afterEach(() => {
  cleanup()
  vi.mocked(toast.success).mockReset()
})

const NOW = "2026-12-20T03:00:00Z"

function workspace(can: Workspace["can"]): Workspace {
  return {
    archived_at: null,
    can,
    created_at: NOW,
    id: "workspace-id",
    name: "Acme",
    slug: "acme",
    updated_at: NOW,
  }
}

describe("WorkspaceSettingsPage", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    state.workspace = workspace({
      archive: false,
      create_member: false,
      create_project: false,
      delete_member: false,
      manage_roles: false,
      read: true,
      read_audit: false,
      read_members: false,
      read_roles: false,
      update: false,
      update_member: false,
    })
    state.update.error = null
    state.update.isError = false
    state.update.isPending = false
    state.update.mutateAsync.mockReset()
    state.update.reset.mockReset()
  })

  it("keeps the form read-only when can.update is false", () => {
    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect((screen.getByLabelText("Workspace name") as HTMLInputElement).disabled).toBe(true)
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull()
    expect(screen.getByLabelText("Slug").getAttribute("readonly")).not.toBeNull()
  })

  it("shows the workspace as not found when can.read is false", () => {
    state.workspace = workspace({ ...state.workspace!.can, read: false })

    render(<WorkspaceSettingsPage workspaceSlug="acme" />)

    expect(screen.getByText(i18n.t("notFound.title"))).not.toBeNull()
    expect(screen.queryByLabelText("Workspace name")).toBeNull()
  })

  it("updates only the workspace name when can.update is true", async () => {
    state.workspace = workspace({ ...state.workspace!.can, update: true })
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
})
