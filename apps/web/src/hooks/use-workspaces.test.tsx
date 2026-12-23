import type { PropsWithChildren } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { renderHook, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

const apiMocks = vi.hoisted(() => ({
  listWorkspaces: vi.fn(),
}))

vi.mock("@/api/endpoints/workspaces", () => apiMocks)

import { useWorkspaces } from "@/hooks/use-workspaces"

afterEach(() => {
  vi.clearAllMocks()
})

describe("useWorkspaces", () => {
  it("loads archived workspaces too so archived URLs can be opened", async () => {
    apiMocks.listWorkspaces.mockResolvedValue({ items: [], next_cursor: null })
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    const wrapper = ({ children }: PropsWithChildren) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    )

    const { result } = renderHook(() => useWorkspaces(), { wrapper })

    await waitFor(() => expect(result.current.data).toEqual({ items: [], next_cursor: null }))
    expect(apiMocks.listWorkspaces).toHaveBeenCalledWith(true)
    queryClient.clear()
  })
})
