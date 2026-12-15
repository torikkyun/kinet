import type { ReactNode } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import type { Me } from "@/api/endpoints/auth"
import { queryKeys } from "@/api/query-keys"
import { useMe } from "@/hooks/use-me"

const getMe = vi.hoisted(() => vi.fn())

vi.mock("@/api/endpoints/auth", () => ({ getMe }))
vi.mock("@/lib/i18n", () => ({
  isLanguage: () => false,
  setLanguage: vi.fn()
}))

function me(id: string): Me {
  return {
    id,
    email: `${id}@example.com`,
    name: id,
    is_godmode: false,
    kind: "human",
    locale: "vi",
    status: "active"
  }
}

function wrapperFor(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

describe("useMe (R11)", () => {
  beforeEach(() => getMe.mockReset())

  it("removes account-scoped cached data when the signed-in user changes", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } }
    })
    queryClient.setQueryData(queryKeys.me, me("user-a"))
    queryClient.setQueryData(queryKeys.workspaces, { items: [] })
    queryClient.setQueryData(queryKeys.setup, {
      closed: true,
      requires_token: false
    })
    getMe.mockResolvedValue(me("user-b"))

    const { result } = renderHook(() => useMe(), {
      wrapper: wrapperFor(queryClient)
    })

    await waitFor(() => expect(result.current.data?.id).toBe("user-b"))
    await waitFor(() => expect(queryClient.getQueryData(queryKeys.workspaces)).toBeUndefined())
    expect(queryClient.getQueryData(queryKeys.me)).toMatchObject({
      id: "user-b"
    })
    expect(queryClient.getQueryData(queryKeys.setup)).toEqual({
      closed: true,
      requires_token: false
    })
  })
})
