import type { ReactNode } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act, renderHook } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useLogout } from "@/hooks/use-logout"

const navigate = vi.hoisted(() => vi.fn())
const logout = vi.hoisted(() => vi.fn())

vi.mock("@tanstack/react-router", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@tanstack/react-router")>()),
  useNavigate: () => navigate,
}))

vi.mock("@/api/endpoints/auth", () => ({ logout }))

function wrapperFor(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

describe("useLogout (S7)", () => {
  beforeEach(() => {
    navigate.mockReset()
    logout.mockReset()
  })

  it("không chuyển trang và không xóa cache khi logout lỗi 500", async () => {
    const queryClient = new QueryClient()
    queryClient.setQueryData(["workspaces"], { items: [] })
    logout.mockRejectedValue(new Error("500"))

    const { result } = renderHook(() => useLogout(), { wrapper: wrapperFor(queryClient) })

    await act(async () => {
      await result.current.mutateAsync().catch(() => undefined)
    })

    expect(navigate).not.toHaveBeenCalled()
    expect(queryClient.getQueryData(["workspaces"])).toEqual({ items: [] })
  })

  it("về /login và xóa cache khi logout thành công 204", async () => {
    const queryClient = new QueryClient()
    queryClient.setQueryData(["workspaces"], { items: [] })
    logout.mockResolvedValue(undefined)

    const { result } = renderHook(() => useLogout(), { wrapper: wrapperFor(queryClient) })

    await act(async () => {
      await result.current.mutateAsync()
    })

    expect(navigate).toHaveBeenCalledWith({ to: "/login", replace: true })
    expect(queryClient.getQueryData(["workspaces"])).toBeUndefined()
  })
})
