import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import type { ReactNode } from "react"

const mocks = vi.hoisted(() => ({
  loading: false,
  members: [] as unknown[],
  sheet: null as null | { onClose: () => void; onRevoked: () => void },
  workspace: {
    archived_at: null as string | null,
    can: { create_member: false, delete_member: false, read_members: true, update_member: false },
  },
  navigate: vi.fn(),
  search: {} as { q?: string },
  resend: {
    error: null as unknown,
    isPending: true,
    variables: "member-a",
  },
}))

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => <a href={to}>{children}</a>,
  useNavigate: () => mocks.navigate,
  useSearch: () => mocks.search,
}))

vi.mock("@/hooks/use-current-workspace", () => ({
  useCurrentWorkspace: () => ({
    workspace: {
      ...mocks.workspace,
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
    data: mocks.loading ? undefined : { items: mocks.members },
    isError: false,
    isLoading: mocks.loading,
  }),
  useResendMemberInvite: () => ({
    ...mocks.resend,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  }),
}))

vi.mock("@/features/members/components/member-detail-sheet", () => ({
  MemberDetailSheet: ({ onClose, onRevoked }: { onClose: () => void; onRevoked: () => void }) => {
    mocks.sheet = { onClose, onRevoked }
    return (
      <button
        type="button"
        onClick={() => {
          onRevoked()
          onClose()
        }}
      >
        Finish revoke
      </button>
    )
  },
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

describe("MembersPage invite in an archived workspace (F5-A)", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    mocks.members = members
    mocks.workspace = {
      archived_at: "2026-12-18T03:00:00Z",
      can: { create_member: false, delete_member: false, read_members: true, update_member: false },
    }
  })

  it("hides the invite action when can.create_member is false", () => {
    render(<MembersPage workspaceSlug="acme" />)

    expect(screen.queryByRole("button", { name: i18n.t("members.invite") })).toBeNull()
  })

  it("shows the invite action when can.create_member is true", () => {
    mocks.workspace = {
      archived_at: null,
      can: { create_member: true, delete_member: false, read_members: true, update_member: false },
    }
    render(<MembersPage workspaceSlug="acme" />)

    expect(screen.getByRole("button", { name: i18n.t("members.invite") })).toBeTruthy()
  })
})

describe("MembersPage focus after revoke (S8)", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    mocks.members = members
    mocks.workspace = {
      archived_at: null,
      can: { create_member: false, delete_member: false, read_members: true, update_member: false },
    }
  })

  it("moves focus to the member search field when a revoke closes the detail", async () => {
    render(<MembersPage workspaceSlug="acme" />)

    fireEvent.click(screen.getAllByText("Member A")[0])
    fireEvent.click(await screen.findByRole("button", { name: "Finish revoke" }))

    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole("textbox", { name: i18n.t("members.search") }),
      ),
    )
  })

  it("keeps focus on the search when the list refresh lands before the revoke callback", async () => {
    const { rerender } = render(<MembersPage workspaceSlug="acme" />)
    const search = screen.getByRole("textbox", { name: i18n.t("members.search") })

    fireEvent.click(screen.getAllByText("Member A")[0])
    // The list refresh lands first, so the sheet is gone before onRevoked runs.
    mocks.members = members.filter((member) => member.user_id !== "member-a")
    rerender(<MembersPage workspaceSlug="acme" />)
    act(() => {
      mocks.sheet?.onRevoked()
      mocks.sheet?.onClose()
    })

    await waitFor(() => expect(document.activeElement).toBe(search))

    // Closing a later detail must not send focus back to the search.
    act(() => search.blur())
    fireEvent.click(screen.getAllByText("Member B")[0])
    act(() => mocks.sheet?.onClose())
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(document.activeElement).not.toBe(search)
  })
})

describe("MembersPage resend pending state (L5)", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    mocks.members = members
    mocks.workspace = {
      archived_at: null,
      can: { create_member: false, delete_member: false, read_members: true, update_member: false },
    }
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

describe("MembersPage mobile cards (review 7)", () => {
  it("leaves the default active status off the card", () => {
    i18n.changeLanguage("en")
    mocks.members = [{ ...members[0], status: "active", invite: null, user_id: "member-c", name: "Member C" }]
    const { container } = render(<MembersPage workspaceSlug="acme" />)

    expect(container.querySelector("article")?.textContent).not.toContain(i18n.t("members.status.active"))
  })

  it("opens the member when the card outside its controls is clicked", () => {
    mocks.members = members
    mocks.sheet = null
    const { container } = render(<MembersPage workspaceSlug="acme" />)
    fireEvent.click(container.querySelector("article dl") as HTMLElement)

    expect(mocks.sheet).not.toBeNull()
  })
})

describe("MembersPage loading (review 3)", () => {
  it("marks the member list loading state as busy and labelled", () => {
    mocks.loading = true
    const { container } = render(<MembersPage workspaceSlug="acme" />)
    mocks.loading = false

    expect(container.querySelector('[aria-busy="true"]')).not.toBeNull()
    expect(screen.getByRole("status", { name: i18n.t("common.loading") })).toBeTruthy()
  })
})

describe("MembersPage search in the URL (U7)", () => {
  beforeEach(() => {
    i18n.changeLanguage("en")
    mocks.members = members
    mocks.search = {}
    mocks.navigate.mockClear()
    mocks.workspace = {
      archived_at: null,
      can: { create_member: false, delete_member: false, read_members: true, update_member: false },
    }
  })

  it("keeps typing local and replaces the URL instead of adding history entries", () => {
    render(<MembersPage workspaceSlug="acme" />)
    const input = screen.getByRole("textbox", { name: i18n.t("members.search") }) as HTMLInputElement

    fireEvent.change(input, { target: { value: "M" } })
    fireEvent.change(input, { target: { value: "Member B" } })

    expect(input.value).toBe("Member B")
    expect(mocks.navigate).toHaveBeenCalledTimes(2)
    for (const [options] of mocks.navigate.mock.calls) expect(options.replace).toBe(true)
  })

  it("follows the URL when the search changes from outside, and keeps its own writes", () => {
    mocks.search = {}
    const { rerender } = render(<MembersPage workspaceSlug="acme" />)
    const input = screen.getByRole("textbox", { name: i18n.t("members.search") }) as HTMLInputElement

    fireEvent.change(input, { target: { value: "ab" } })
    mocks.search = { q: "ab" }
    rerender(<MembersPage workspaceSlug="acme" />)
    expect(input.value).toBe("ab")

    mocks.search = {}
    rerender(<MembersPage workspaceSlug="acme" />)
    expect(input.value).toBe("")
  })

  it("starts with the search value from the URL", () => {
    mocks.search = { q: "Member B" }
    render(<MembersPage workspaceSlug="acme" />)

    expect((screen.getByRole("textbox", { name: i18n.t("members.search") }) as HTMLInputElement).value).toBe("Member B")
    expect(screen.queryAllByText("Member A")).toHaveLength(0)
  })
})
