import { renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useCurrentWorkspace } from "@/hooks/use-current-workspace"

const route = vi.hoisted(() => ({
  workspaceSlug: undefined as string | undefined,
}))
const workspaces = vi.hoisted(() => ({
  items: [
    { slug: "acme", name: "Acme", archived_at: null as string | null },
    { slug: "beta", name: "Beta", archived_at: null as string | null },
    { slug: "gamma", name: "Gamma", archived_at: "2026-12-20T03:00:00Z" as string | null },
  ],
}))

vi.mock("@tanstack/react-router", () => ({
  useParams: () => route,
}))

vi.mock("@/hooks/use-workspaces", () => ({
  useWorkspaces: () => ({ data: workspaces }),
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

  it("still finds an archived workspace when its slug is in the URL", async () => {
    route.workspaceSlug = "gamma"
    const { result } = renderHook(() => useCurrentWorkspace())

    await waitFor(() => expect(result.current.workspace?.slug).toBe("gamma"))
    expect(result.current.workspace?.name).toBe("Gamma")
  })

  it("skips archived workspaces when no workspace slug is in the URL", async () => {
    window.localStorage.setItem("kinet_current_workspace", "gamma")
    const { result } = renderHook(() => useCurrentWorkspace())

    await waitFor(() => expect(result.current.workspace?.slug).toBe("acme"))
    expect(window.localStorage.getItem("kinet_current_workspace")).toBe("gamma")
  })
})
