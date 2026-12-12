import type { ReactNode } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act, renderHook } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { queryKeys } from "@/api/query-keys"
import { useLogin } from "@/features/auth/hooks/use-auth-actions"

const login = vi.hoisted(() => vi.fn())

vi.mock("@/api/endpoints/auth", () => ({
  activate: vi.fn(),
  forgotPassword: vi.fn(),
  login,
  resetPassword: vi.fn(),
}))

vi.mock("@/api/endpoints/setup", () => ({ createSetup: vi.fn() }))

const ME_B = {
  id: "u-b",
  email: "b@example.com",
  name: "B",
  locale: "vi" as const,
  kind: "human" as const,
  status: "active" as const,
  is_godmode: false,
}

function wrapperFor(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

describe("useLogin (C1)", () => {
  beforeEach(() => {
    login.mockReset()
  })

  it("xóa cache của người trước trước khi ghi người mới", async () => {
    const queryClient = new QueryClient()
    queryClient.setQueryData(queryKeys.workspaces, {
      items: [{ slug: "acme", name: "Acme Studio" }],
      next_cursor: null,
    })
    queryClient.setQueryData(["private-members"], ["a"])

    login.mockResolvedValue(ME_B)
    const { result } = renderHook(() => useLogin(), { wrapper: wrapperFor(queryClient) })

    await act(async () => {
      await result.current.mutateAsync({ email: "b@example.com", password: "mat-khau-b" })
    })

    expect(queryClient.getQueryData(queryKeys.workspaces)).toBeUndefined()
    expect(queryClient.getQueryData(["private-members"])).toBeUndefined()
    expect(queryClient.getQueryData(queryKeys.me)).toEqual(ME_B)
  })
})
