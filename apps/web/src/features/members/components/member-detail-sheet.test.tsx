import type { PropsWithChildren, ReactNode } from "react"
import { cleanup, render, screen } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { afterEach, describe, expect, it, vi } from "vitest"

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => <a href={to}>{children}</a>,
  useNavigate: () => vi.fn(),
}))

vi.mock("@/hooks/use-me", () => ({
  useMe: () => ({ data: { id: "another-user", is_godmode: false } }),
}))

vi.mock("../hooks/use-members", () => ({
  useRemoveMember: () => ({
    error: null,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(),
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
  can: { archive: false, read_audit: false, read_members: true, update: false, update_members: false },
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
