import { fireEvent, render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const validationError = vi.hoisted(() => ({ loc: [] as (string | number)[] }))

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
          const nextError = new ApiError(422, "VALIDATION_FAILED", {
            errors: [{ loc: validationError.loc, type: "missing" }],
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
    i18n.changeLanguage("vi")
  })

  it.each([
    ["overrides", ["body", "overrides"]],
    ["nested override role", ["body", "overrides", 0, "role_id"]],
  ])("shows validation feedback for %s", async (_label, loc) => {
    validationError.loc = loc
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
  })
})
