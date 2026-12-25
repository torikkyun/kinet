import type { ReactNode } from "react"
import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => <a href={to}>{children}</a>,
}))

import { ApiError } from "@/api/client"
import type { WorkspaceMember } from "@/api/endpoints/members"
import { MemberEmailStatus, MemberStatus } from "@/features/members/components/member-status"
import "@/lib/i18n"
import { i18n } from "@/lib/i18n"

afterEach(cleanup)

const member: WorkspaceMember = {
  can: { delete: false, resend_invite: true, update: false },
  email: "member@example.com",
  invite: { status: "failed" },
  name: "Member",
  projects: [],
  status: "invited",
  user_id: "member-id",
}

describe("MemberEmailStatus godmode email link (S4)", () => {
  it("links to email settings for a failed invitation", () => {
    render(<MemberEmailStatus member={member} isGodmode />)

    expect(screen.getByRole("link").getAttribute("href")).toBe("/god/email")
  })

  it("links to email settings for SMTP_NOT_CONFIGURED resend errors", () => {
    const sentMember = { ...member, invite: { status: "sent" } as const }

    render(
      <MemberEmailStatus
        member={sentMember}
        isGodmode
        error={new ApiError(503, "SMTP_NOT_CONFIGURED", {})}
      />,
    )

    expect(screen.getByRole("link").getAttribute("href")).toBe("/god/email")
  })

  it("does not link to email settings when the resend cooldown is active", () => {
    render(
      <MemberEmailStatus
        member={member}
        isGodmode
        error={new ApiError(429, "RESEND_TOO_SOON")}
      />,
    )

    expect(screen.queryByRole("link")).toBeNull()
    expect(screen.getByText(i18n.t("errors.RESEND_TOO_SOON"))).not.toBeNull()
  })

  it("does not show the email settings link to non-godmode users", () => {
    render(<MemberEmailStatus member={member} />)

    expect(screen.queryByRole("link")).toBeNull()
  })
})

describe("MemberStatus badges (U2, C6)", () => {
  it("shows an active member as plain text, not a badge", () => {
    render(<MemberStatus member={{ ...member, status: "active", invite: undefined }} />)

    expect(screen.getByText(i18n.t("members.status.active")).closest("[data-slot=badge]")).toBeNull()
  })

  it("keeps the invited badge but drops the sent badge", () => {
    render(<MemberStatus member={{ ...member, invite: { status: "sent" } }} />)

    expect(screen.getByText(i18n.t("members.status.invited")).closest("[data-slot=badge]")).not.toBeNull()
    expect(screen.queryByText("Đã gửi")).toBeNull()
  })

  it("keeps the failed badge", () => {
    render(<MemberStatus member={member} />)

    expect(screen.getByText(i18n.t("members.inviteStatus.failed"))).not.toBeNull()
  })
})
