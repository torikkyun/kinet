import { cleanup, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const mocks = vi.hoisted(() => ({
  members: [] as unknown[],
  resend: {
    error: null as unknown,
    isPending: true,
    variables: "member-a",
  },
}))

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({
    workspace: {
      can: { create_member: false, read_members: true, update_member: false },
      name: "Acme",
      slug: "acme",
    },
    workspaces: { data: [{ slug: "acme" }], isError: false },
  }),
}))

vi.mock("@/hooks/use-projects", () => ({
  useAssignableRoles: () => ({ data: { items: [] }, isLoading: false }),
  useProjects: () => ({
    data: { items: [] },
    isError: false,
    isLoading: false,
  }),
}))

vi.mock("@/features/members/hooks/use-members", () => ({
  useMembers: () => ({
    data: { items: mocks.members },
    isError: false,
    isLoading: false,
  }),
  useResendMemberInvite: () => ({
    ...mocks.resend,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  }),
}))

vi.mock("@/features/members/components/member-detail-sheet", () => ({
  MemberDetailSheet: () => null,
}))

vi.mock("@/features/members/components/member-invite-dialog", () => ({
  MemberInviteDialog: () => null,
}))

import type { WorkspaceMember } from "@/api/endpoints/members"
import { MembersPage } from "@/features/members/members-page"
import { i18n } from "@/lib/i18n"

afterEach(cleanup)

const members: WorkspaceMember[] = [
  {
    can: { delete: false, resend_invite: true, update: false },
    email: "a@example.com",
    invite: { status: "failed" },
    name: "Member A",
    projects: [],
    status: "invited",
    user_id: "member-a",
  },
  {
    can: { delete: false, resend_invite: true, update: false },
    email: "b@example.com",
    invite: { status: "failed" },
    name: "Member B",
    projects: [],
    status: "invited",
    user_id: "member-b",
  },
]

describe("MembersPage resend pending state (L5)", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    mocks.members = members
    mocks.resend = {
      error: null,
      isPending: true,
      variables: "member-a",
    }
  })

  it("disables resend only for the member whose invite is pending", () => {
    render(<MembersPage workspaceSlug="acme" />)

    const rows = screen.getAllByRole("row")
    const resendLabel = i18n.t("members.resendInvite")

    expect(within(rows[1]).getByRole("button", { name: resendLabel })).toHaveProperty(
      "disabled",
      true,
    )
    expect(within(rows[2]).getByRole("button", { name: resendLabel })).toHaveProperty(
      "disabled",
      false,
    )
  })
})
