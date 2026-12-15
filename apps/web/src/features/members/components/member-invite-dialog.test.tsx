import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { toast } from "sonner"

const inviteMock = vi.hoisted(() => ({
  loc: [] as (string | number)[],
  shouldFail: true,
}))

vi.mock("sonner", () => ({ toast: { success: vi.fn() } }))

vi.mock("../hooks/use-members", async () => {
  const React = await import("react")
  const { ApiError } = await import("@/api/client")

  return {
    useInviteMember: () => {
      const [error, setError] = React.useState<InstanceType<typeof ApiError> | null>(null)

      return {
        error,
        isError: error !== null,
        isPending: false,
        reset: () => setError(null),
        mutateAsync: async () => {
          if (!inviteMock.shouldFail) {
            return { user_id: "member-id", email: "member@example.com", name: "" }
          }
          const nextError = new ApiError(422, "VALIDATION_FAILED", {
            errors: [{ loc: inviteMock.loc, type: "missing" }],
          })
          setError(nextError)
          throw nextError
        },
      }
    },
  }
})

vi.mock("@/hooks/use-me", () => ({
  useMe: () => ({ data: { is_godmode: false } }),
}))

import "@/lib/i18n"
import { MemberInviteDialog } from "@/features/members/components/member-invite-dialog"
import { i18n } from "@/lib/i18n"

describe("MemberInviteDialog override validation", () => {
  beforeEach(() => {
    inviteMock.shouldFail = true
    vi.clearAllMocks()
    i18n.changeLanguage("vi")
  })

  it.each([
    ["overrides", ["body", "overrides"]],
    ["nested override role", ["body", "overrides", 0, "role_id"]],
  ])("shows validation feedback for %s", async (_label, loc) => {
    inviteMock.loc = loc
    render(
      <MemberInviteDialog
        workspaceSlug="acme"
        workspaceName="Acme"
        projects={[]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        onClose={() => {}}
      />,
    )

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "member@example.com" },
    })
    fireEvent.submit(screen.getByLabelText("Email").closest("form")!)

    expect(await screen.findByText(i18n.t("errors.VALIDATION_FAILED"))).toBeTruthy()
  })

  it("shows the translated email language label", () => {
    render(
      <MemberInviteDialog
        workspaceSlug="acme"
        workspaceName="Acme"
        projects={[]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        onClose={() => {}}
      />,
    )

    expect(screen.getByLabelText("Ngôn ngữ email").textContent).toContain("Tiếng Việt")
    expect(screen.getByRole("button", { name: i18n.t("common.close") })).toBeTruthy()
  })

  it("shows a success toast after an invitation succeeds", async () => {
    inviteMock.shouldFail = false
    render(
      <MemberInviteDialog
        workspaceSlug="acme"
        workspaceName="Acme"
        projects={[]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        onClose={() => {}}
      />,
    )

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "member@example.com" },
    })
    fireEvent.submit(screen.getByLabelText("Email").closest("form")!)

    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith(
        i18n.t("members.toast.invited", { name: "member@example.com" }),
      ),
    )
  })
})
