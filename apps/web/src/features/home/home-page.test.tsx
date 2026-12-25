import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { i18n } from "@/lib/i18n"

const state = vi.hoisted(() => ({
  data: {
    items: [] as { slug: string; name: string; archived_at: string | null }[],
  },
  isError: false,
  error: null as unknown,
  refetch: vi.fn(),
}))

vi.mock("@tanstack/react-router", () => ({
  Navigate: ({ to, params }: { to: string; params?: { workspaceSlug?: string } }) => (
    <output
      data-testid="navigate"
      data-to={to}
      data-slug={params?.workspaceSlug ?? ""}
    />
  ),
}))

vi.mock("@/hooks/use-workspaces", () => ({
  useWorkspaces: () => state,
}))

import { HomePage } from "@/features/home/home-page"

afterEach(() => {
  cleanup()
})

describe("HomePage", () => {
  it("shows a titled busy loading state while workspaces load", () => {
    const data = state.data
    state.data = undefined as unknown as typeof data
    const { container } = render(<HomePage />)
    state.data = data

    expect(container.querySelector('[aria-busy="true"]')).not.toBeNull()
  })

  it("redirects to the first active workspace and skips archived ones", () => {
    state.data = {
      items: [
        { slug: "old", name: "Old", archived_at: "2026-12-20T03:00:00Z" },
        { slug: "acme", name: "Acme", archived_at: null },
      ],
    }

    render(<HomePage />)

    const navigate = screen.getByTestId("navigate")
    expect(navigate.getAttribute("data-slug")).toBe("acme")
    expect(navigate.getAttribute("data-to")).toBe("/w/$workspaceSlug")
  })

  it("shows the empty state when only archived workspaces exist", () => {
    state.data = {
      items: [{ slug: "old", name: "Old", archived_at: "2026-12-20T03:00:00Z" }],
    }

    render(<HomePage />)

    expect(screen.queryByTestId("navigate")).toBeNull()
    expect(screen.getByText(i18n.t("home.title"))).not.toBeNull()
  })
})
