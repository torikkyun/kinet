import type { PropsWithChildren, ReactNode } from "react"
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { afterEach, describe, expect, it, vi } from "vitest"

const removeMutate = vi.hoisted(() => vi.fn())
const rolesHook = vi.hoisted(() => vi.fn())

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => <a href={to}>{children}</a>,
  useNavigate: () => vi.fn(),
}))

vi.mock("@/hooks/use-projects", () => ({
  useAssignableRoles: (...args: unknown[]) => {
    rolesHook(...args)
    return { data: { items: [] }, error: null, isError: false, isFetching: false, isLoading: false, refetch: vi.fn() }
  },
  useUpdateProjectMember: () => ({ error: null, isError: false, isPending: false, mutateAsync: vi.fn(), reset: vi.fn() }),
  useRemoveProjectOverride: () => ({ error: null, isError: false, isPending: false, mutateAsync: vi.fn(), reset: vi.fn() }),
}))

vi.mock("@/hooks/use-me", () => ({
  useMe: () => ({ data: { id: "another-user", is_godmode: false } }),
}))

vi.mock("../hooks/use-members", () => ({
  useRemoveMember: () => ({
    error: null,
    isError: false,
    isPending: false,
    mutateAsync: removeMutate,
    reset: vi.fn(),
  }),
  useUpdateMember: () => ({
    error: null,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  }),
}))

import type { WorkspaceMember } from "@/api/endpoints/members"
import type { Project } from "@/api/endpoints/projects"
import type { components } from "@/api/schema.gen"
import { MemberDetailSheet } from "@/features/members/components/member-detail-sheet"
import "@/lib/i18n"
import { i18n } from "@/lib/i18n"

afterEach(cleanup)

const workspace: components["schemas"]["WorkspaceRead"] = {
  archived_at: null,
  can: {
    archive: false,
    create_member: false,
    create_project: false,
    delete_member: false,
    manage_roles: false,
    read: true,
    read_audit: false,
    read_members: true,
    read_roles: false,
    update: false,
    update_member: false,
  },
  created_at: "2026-01-01T00:00:00Z",
  id: "workspace-id",
  name: "Acme",
  slug: "acme",
  updated_at: "2026-01-01T00:00:00Z",
}

const member: WorkspaceMember = {
  can: { delete: false, resend_invite: false, update: false },
  email: "member@example.com",
  name: "Member",
  projects: [],
  status: "active",
  user_id: "member-id",
}

const project: Project = {
  can: { archive: false, read_audit: false, read_work_items: false, create_work_item: false, assign_work_item: false, read_deleted_work_items: false, read_states: false, create_state: false, update_state: false, delete_state: false, read_labels: false, create_label: false, update_label: false, delete_label: false, read_members: true, update: false, update_members: false },
  created_at: "2026-01-01T00:00:00Z",
  id: "project-id",
  key: "WEB",
  name: "Web",
  updated_at: "2026-01-01T00:00:00Z",
  workspace_id: "workspace-id",
}

function createWrapper({ children }: PropsWithChildren) {
  return (
    <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
  )
}

describe("MemberDetailSheet close button (S7)", () => {
  it("uses the localized close label", () => {
    i18n.changeLanguage("vi")
    render(
      <MemberDetailSheet
        workspaceSlug="acme"
        workspace={workspace}
        projects={[]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        member={member}
        resendPending={false}
        resendError={null}
        resendErrorUserId={undefined}
        onResend={() => {}}
        onClose={() => {}}
      />,
      { wrapper: createWrapper },
    )

    expect(screen.getByRole("button", { name: i18n.t("common.close") })).toBeTruthy()
  })

  it("labels inaccessible projects as having no project-specific role", () => {
    i18n.changeLanguage("vi")
    render(
      <MemberDetailSheet
        workspaceSlug="acme"
        workspace={workspace}
        projects={[project]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        member={{
          ...member,
          projects: [
            {
              can: { delete: false, update: false },
              has_access: false,
              is_override: false,
              project_key: "WEB",
              project_name: "Web",
              role_id: null,
              role_name: null,
            },
          ],
        }}
        resendPending={false}
        resendError={null}
        resendErrorUserId={undefined}
        onResend={() => {}}
        onClose={() => {}}
      />,
      { wrapper: createWrapper },
    )

    const projectRow = screen.getByText("WEB").closest("li")
    expect(projectRow?.textContent).toContain("Chưa có role riêng")
    expect(projectRow?.textContent).not.toContain("Role workspace")
  })
})

describe("MemberDetailSheet in an archived workspace (F5-A)", () => {
  const archivedWorkspace: components["schemas"]["WorkspaceRead"] = {
    ...workspace,
    archived_at: "2026-12-18T03:00:00Z",
    can: { ...workspace.can, delete_member: true, update_member: false },
  }

  it("keeps the revoke action for a member who can be removed", () => {
    i18n.changeLanguage("en")
    render(
      <MemberDetailSheet
        workspaceSlug="acme"
        workspace={archivedWorkspace}
        projects={[]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        member={{ ...member, can: { ...member.can, delete: true } }}
        resendPending={false}
        resendError={null}
        resendErrorUserId={undefined}
        onResend={() => {}}
        onClose={() => {}}
      />,
      { wrapper: createWrapper },
    )

    const revoke = screen.getByRole("button", { name: i18n.t("members.revoke") })
    expect(revoke).toHaveProperty("disabled", false)
  })

  it("calls onRevoked before onClose once the revoke succeeds", async () => {
    i18n.changeLanguage("en")
    const calls: string[] = []
    removeMutate.mockImplementation(async () => {
      calls.push("removed")
    })
    render(
      <MemberDetailSheet
        workspaceSlug="acme"
        workspace={archivedWorkspace}
        projects={[]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        member={{ ...member, can: { ...member.can, delete: true } }}
        resendPending={false}
        resendError={null}
        resendErrorUserId={undefined}
        onResend={() => {}}
        onClose={() => calls.push("closed")}
        onRevoked={() => calls.push("revoked")}
      />,
      { wrapper: createWrapper },
    )

    fireEvent.click(screen.getByRole("button", { name: i18n.t("members.revoke") }))
    const dialog = await screen.findByRole("alertdialog")
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("members.revoke") }))

    await vi.waitFor(() => expect(calls).toEqual(["removed", "revoked", "closed"]))
    removeMutate.mockReset()
  })

  it("does not offer a workspace role change when can.update_member is false", () => {
    i18n.changeLanguage("en")
    const { container } = render(
      <MemberDetailSheet
        workspaceSlug="acme"
        workspace={archivedWorkspace}
        projects={[]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        member={{ ...member, can: { ...member.can, delete: true } }}
        resendPending={false}
        resendError={null}
        resendErrorUserId={undefined}
        onResend={() => {}}
        onClose={() => {}}
      />,
      { wrapper: createWrapper },
    )

    expect(container.querySelector("#member-workspace-role")).toBeNull()
  })
})

describe("MemberDetailSheet project role rows (C1)", () => {
  it("loads a row's role list only after the row is opened", async () => {
    i18n.changeLanguage("en")
    rolesHook.mockClear()
    render(
      <MemberDetailSheet
        workspaceSlug="acme"
        workspace={workspace}
        projects={[{ ...project, can: { ...project.can, update_members: true } }]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        member={{
          ...member,
          projects: [
            {
              can: { delete: true, update: true },
              has_access: true,
              is_override: false,
              project_key: "WEB",
              project_name: "Web",
              role_id: null,
              role_name: "Viewer",
            },
          ],
        }}
        resendPending={false}
        resendError={null}
        resendErrorUserId={undefined}
        onResend={() => {}}
        onClose={() => {}}
      />,
      { wrapper: createWrapper },
    )

    expect(rolesHook).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole("button", { name: /Set override/ }))
    expect(rolesHook).toHaveBeenCalledWith("acme", "WEB")
  })
})
