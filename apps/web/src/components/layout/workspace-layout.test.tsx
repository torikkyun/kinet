import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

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

afterEach(() => {
  cleanup()
})

describe("WorkspaceLayout", () => {
  it("renders an archived workspace opened from its URL", () => {
    render(<WorkspaceLayout />)

    expect(screen.getByText("Workspace outlet")).not.toBeNull()
  })
})
