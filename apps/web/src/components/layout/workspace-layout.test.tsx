import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({
  workspaceSlug: "gamma",
  data: {
    items: [
      { slug: "acme", name: "Acme", archived_at: null as string | null },
      {
        slug: "gamma",
        name: "Gamma",
        archived_at: "2026-12-20T03:00:00Z" as string | null,
      },
    ],
  },
  isError: false,
  error: null as unknown,
  refetch: vi.fn(),
}))

vi.mock("@tanstack/react-router", () => ({
  Outlet: () => <p>Workspace outlet</p>,
  useParams: () => ({ workspaceSlug: state.workspaceSlug }),
}))

vi.mock("@/hooks/use-workspaces", () => ({
  useWorkspaces: () => state,
}))

import { WorkspaceLayout } from "@/components/layout/workspace-layout"
import { i18n } from "@/lib/i18n"

beforeEach(() => {
  i18n.changeLanguage("en")
  state.workspaceSlug = "gamma"
})

afterEach(() => {
  cleanup()
})

describe("WorkspaceLayout", () => {
  it("shows a titled, busy loading state while workspaces load", () => {
    const data = state.data
    state.data = undefined as unknown as typeof data
    const { container } = render(<WorkspaceLayout />)
    state.data = data

    expect(container.querySelector("[aria-busy=\"true\"]")).not.toBeNull()
    expect(screen.getByRole("status", { name: i18n.t("common.loading") })).toBeTruthy()
  })

  it("renders an archived workspace opened from its URL with a read-only notice", () => {
    render(<WorkspaceLayout />)

    expect(screen.getByText("Workspace outlet")).not.toBeNull()
    expect(screen.getByRole("alert").textContent).toContain(
      i18n.t("archive.workspaceNoticeTitle"),
    )
    expect(screen.getByRole("alert").textContent).toContain(
      i18n.t("archive.workspaceNoticeDescription"),
    )
  })

  it("shows no read-only notice for an active workspace", () => {
    state.workspaceSlug = "acme"
    render(<WorkspaceLayout />)

    expect(screen.getByText("Workspace outlet")).not.toBeNull()
    expect(screen.queryByRole("alert")).toBeNull()
  })
})
