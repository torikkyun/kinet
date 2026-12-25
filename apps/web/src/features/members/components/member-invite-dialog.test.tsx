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

vi.mock("@/hooks/use-projects", () => ({
  useAssignableRoles: () => ({
    data: { items: [] },
    isError: false,
    isFetching: false,
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
}))

import "@/lib/i18n"
import { MemberInviteDialog } from "@/features/members/components/member-invite-dialog"
import { i18n } from "@/lib/i18n"
import type { Project } from "@/api/endpoints/projects"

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

  it("links the invalid email and name inputs to their visible errors", async () => {
    inviteMock.loc = ["body", "email"]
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

    const email = screen.getByLabelText("Email")
    fireEvent.change(email, { target: { value: "member@example.com" } })
    fireEvent.submit(email.closest("form")!)

    await screen.findByText(i18n.t("errors.VALIDATION_FAILED"))
    expect(email.getAttribute("aria-describedby")).toBe("member-invite-email-error")
    expect(document.getElementById("member-invite-email-error")?.textContent).toBe(
      i18n.t("errors.VALIDATION_FAILED"),
    )
    expect(screen.getByLabelText(i18n.t("members.name")).getAttribute("aria-describedby")).toBeNull()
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

  it("labels an unset project override as no project-specific role", () => {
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

    render(
      <MemberInviteDialog
        workspaceSlug="acme"
        workspaceName="Acme"
        projects={[project]}
        roles={[]}
        rolesLoading={false}
        rolesError={null}
        onRetryRoles={() => {}}
        onClose={() => {}}
      />,
    )

    expect(screen.getByText(i18n.t("members.inheritWorkspace"))).toBeTruthy()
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
