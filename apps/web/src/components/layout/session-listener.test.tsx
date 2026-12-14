import type { ReactNode } from "react"
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query"
import { render, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { UNAUTHORIZED_EVENT, WORKSPACE_ACCESS_ERROR_EVENT, api } from "@/api/client"
import { queryKeys } from "@/api/query-keys"
import { SessionListener } from "@/components/layout/session-listener"

const navigate = vi.hoisted(() => vi.fn())

vi.mock("@tanstack/react-router", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@tanstack/react-router")>()),
  useNavigate: () => navigate
}))

function renderListener(queryClient: QueryClient) {
  function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
  return render(<SessionListener />, { wrapper: Wrapper })
}

function WorkspaceProjectsQuery() {
  useQuery({
    queryKey: [...queryKeys.workspace("acme"), "projects"],
    queryFn: () => api("/workspaces/acme/projects"),
  })
  return null
}

describe("SessionListener (R1, R2)", () => {
  beforeEach(() => {
    navigate.mockReset()
    window.history.replaceState(null, "", "/")
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it("giữ cache setup và xóa các cache khác khi hết phiên (R1)", async () => {
    navigate.mockResolvedValue(undefined)
    const queryClient = new QueryClient()
    queryClient.setQueryData(queryKeys.setup, {
      closed: false,
      requires_token: false
    })
    queryClient.setQueryData(queryKeys.me, { id: "u-1" })
    queryClient.setQueryData(queryKeys.workspaces, {
      items: [],
      next_cursor: null
    })

    const { unmount } = renderListener(queryClient)
    window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT))

    await waitFor(() => expect(queryClient.getQueryData(queryKeys.workspaces)).toBeUndefined())
    expect(queryClient.getQueryData(queryKeys.setup)).toEqual({
      closed: false,
      requires_token: false
    })
    unmount()
  })

  it("bỏ cache me trước khi điều hướng xong (R2)", async () => {
    navigate.mockReturnValue(new Promise(() => {}))
    const queryClient = new QueryClient()
    queryClient.setQueryData(queryKeys.me, { id: "u-1" })

    const { unmount } = renderListener(queryClient)
    window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT))

    await waitFor(() => expect(queryClient.getQueryData(queryKeys.me)).toBeUndefined())
    unmount()
  })

  it("refreshes workspace state after a scoped permission error (D5)", async () => {
    const queryClient = new QueryClient()
    queryClient.setQueryData(queryKeys.workspaces, { items: [] })

    const { unmount } = renderListener(queryClient)
    window.dispatchEvent(new Event(WORKSPACE_ACCESS_ERROR_EVENT))

    await waitFor(() =>
      expect(queryClient.getQueryState(queryKeys.workspaces)?.isInvalidated).toBe(true)
    )
    unmount()
  })

  it.each([403, 404])(
    "does not refetch child queries after a %s write error (D5)",
    async (writeStatus) => {
      const requests: string[] = []
      const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const method = init?.method ?? "GET"
        const path = new URL(input.toString(), window.location.origin).pathname
        requests.push(`${method} ${path}`)
        const status = method === "GET" ? 404 : writeStatus
        return new Response(JSON.stringify({ error: { code: "NOT_FOUND" } }), {
          status,
          headers: { "content-type": "application/json" },
        })
      })
      vi.stubGlobal("fetch", fetchMock)
      const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
      })

      const { unmount } = render(
        <QueryClientProvider client={queryClient}>
          <SessionListener />
          <WorkspaceProjectsQuery />
        </QueryClientProvider>,
      )
      await waitFor(() => expect(requests).toEqual(["GET /api/v1/workspaces/acme/projects"]))

      await expect(
        api("/workspaces/acme/projects", {
          method: "POST",
          body: JSON.stringify({ name: "Alpha" }),
        }),
      ).rejects.toMatchObject({ status: writeStatus })
      await new Promise((resolve) => setTimeout(resolve, 50))

      expect(requests).toEqual([
        "GET /api/v1/workspaces/acme/projects",
        "POST /api/v1/workspaces/acme/projects",
      ])
      unmount()
    },
  )
})
