import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({
  update: {
    error: null as unknown,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  },
  roles: {
    data: { items: [{ id: "role-editor", name: "Editor" }, { id: "role-viewer", name: "Viewer" }] },
    error: null as unknown,
    isError: false,
    isFetching: false,
    isLoading: false,
  },
  rolesHook: vi.fn(),
}))

vi.mock("@/hooks/use-projects", () => ({
  useAssignableRoles: (...args: unknown[]) => {
    state.rolesHook(...args)
    return { ...state.roles, refetch: vi.fn() }
  },
  useUpdateProjectMember: () => state.update,
}))

// A native select keeps the tests on behaviour; the real component is a base-ui popup.
vi.mock("@/components/role-select", () => ({
  RoleSelect: ({
    id,
    roles,
    value,
    onValueChange,
    disabled,
  }: {
    id: string
    roles: { id: string; name: string }[]
    value: string | null
    onValueChange: (value: string | null) => void
    disabled?: boolean
  }) => (
    <select
      id={id}
      aria-label="role"
      value={value ?? ""}
      disabled={disabled}
      onChange={(event) => onValueChange(event.target.value || null)}
    >
      <option value="">none</option>
      {roles.map((role) => (
        <option key={role.id} value={role.id}>
          {role.name}
        </option>
      ))}
    </select>
  ),
}))

import type { MemberProjectRead } from "@/api/endpoints/members"
import type { Project } from "@/api/endpoints/projects"
import { ProjectRoleForm } from "@/features/members/components/project-role-form"
import "@/lib/i18n"
import { i18n } from "@/lib/i18n"

const project: Project = {
  can: {
    archive: false,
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
    read_members: true,
    update: false,
    update_members: true,
  },
  created_at: "2026-01-01T00:00:00Z",
  id: "project-id",
  key: "WEB",
  name: "Web",
  updated_at: "2026-01-01T00:00:00Z",
  workspace_id: "workspace-id",
}

const memberProject: MemberProjectRead = {
  can: { delete: true, update: true },
  has_access: true,
  is_override: false,
  project_key: "WEB",
  project_name: "Web",
  role_id: "role-viewer",
  role_name: "Viewer",
}

const member = { user_id: "member-id", name: "Member", email: "member@example.com" }

function renderForm(onDone = vi.fn()) {
  render(
    <ProjectRoleForm
      workspaceSlug="acme"
      project={project}
      member={member}
      memberProject={memberProject}
      onDone={onDone}
    />,
  )
  return { onDone }
}

function pickRole(roleId: string) {
  fireEvent.change(screen.getByRole("combobox", { name: "role" }), { target: { value: roleId } })
}

function saveButton() {
  return screen.getByRole("button", { name: i18n.t("members.saveOverride") })
}

beforeEach(() => {
  i18n.changeLanguage("en")
  vi.clearAllMocks()
  state.update.error = null
  state.update.isError = false
  state.update.isPending = false
  state.roles.isLoading = false
  state.roles.isError = false
  state.update.mutateAsync.mockResolvedValue({ name: "Member", email: "member@example.com", role_name: "Editor" })
})

afterEach(cleanup)

describe("ProjectRoleForm", () => {
  it("does not save when a role is only picked", () => {
    renderForm()

    pickRole("role-editor")

    expect(state.update.mutateAsync).not.toHaveBeenCalled()
  })

  it("saves the picked role for this user and closes", async () => {
    const { onDone } = renderForm()

    pickRole("role-editor")
    fireEvent.click(saveButton())

    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(state.update.mutateAsync).toHaveBeenCalledWith({ userId: "member-id", roleId: "role-editor" })
  })

  it("keeps the picked role and shows the error when saving fails", () => {
    state.update.isError = true
    state.update.error = new Error("boom")
    renderForm()

    pickRole("role-editor")

    expect((screen.getByRole("combobox", { name: "role" }) as HTMLSelectElement).value).toBe("role-editor")
    expect(screen.getByRole("alert")).toBeTruthy()
  })

  it("moves focus to the save button when saving fails", async () => {
    state.update.mutateAsync.mockRejectedValueOnce(new Error("boom"))
    renderForm()

    pickRole("role-editor")
    fireEvent.click(saveButton())

    await waitFor(() => expect(document.activeElement).toBe(saveButton()))
  })

  it("closes without calling the API on cancel", () => {
    const { onDone } = renderForm()

    pickRole("role-editor")
    fireEvent.click(screen.getByRole("button", { name: i18n.t("projects.cancel") }))

    expect(onDone).toHaveBeenCalledTimes(1)
    expect(state.update.mutateAsync).not.toHaveBeenCalled()
  })

  it("locks save and cancel while a save is running", () => {
    state.update.isPending = true
    renderForm()

    expect(screen.getByRole("button", { name: i18n.t("common.saving") }).hasAttribute("disabled")).toBe(true)
    expect(screen.getByRole("button", { name: i18n.t("projects.cancel") }).hasAttribute("disabled")).toBe(true)
  })

  it("loads the role list when the form mounts", () => {
    renderForm()

    expect(state.rolesHook).toHaveBeenCalledWith("acme", "WEB")
  })

  it("keeps focus inside the form while roles load", () => {
    state.roles.isLoading = true
    renderForm()

    expect(document.activeElement).toBe(document.querySelector("form"))
  })
})
