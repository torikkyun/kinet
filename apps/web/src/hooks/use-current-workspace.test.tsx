import { renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useCurrentWorkspace } from "@/hooks/use-current-workspace"

const route = vi.hoisted(() => ({
  workspaceSlug: undefined as string | undefined
}))
const workspaces = vi.hoisted(() => ({
  items: [
    { slug: "acme", name: "Acme" },
    { slug: "beta", name: "Beta" }
  ]
}))

vi.mock("@tanstack/react-router", () => ({
  useParams: () => route
}))

vi.mock("@/hooks/use-workspaces", () => ({
  useWorkspaces: () => ({ data: workspaces })
}))

describe("useCurrentWorkspace (D4)", () => {
  beforeEach(() => {
    route.workspaceSlug = undefined
    window.localStorage.clear()
  })

  it("keeps the last URL workspace selected outside workspace routes", async () => {
    route.workspaceSlug = "beta"
    const { result, rerender } = renderHook(() => useCurrentWorkspace())

    await waitFor(() => expect(window.localStorage.getItem("kinet_current_workspace")).toBe("beta"))

    route.workspaceSlug = undefined
    rerender()
    expect(result.current.workspace?.slug).toBe("beta")
  })
})
