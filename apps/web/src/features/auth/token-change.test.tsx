import type { ReactNode } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { cleanup, render, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { ActivatePage } from "@/features/auth/activate-page"
import { ResetPage } from "@/features/auth/reset-page"
import "@/lib/i18n"

const tokenState = vi.hoisted(() => ({ token: "tok-1" as string | null }))
const resetReset = vi.hoisted(() => vi.fn())
const activateReset = vi.hoisted(() => vi.fn())

vi.mock("@tanstack/react-router", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@tanstack/react-router")>()),
  useNavigate: () => vi.fn(),
}))

vi.mock("@/features/auth/token", () => ({
  useHashToken: () => ({ token: tokenState.token }),
}))

vi.mock("@/features/auth/hooks/use-auth-actions", () => ({
  useResetPassword: () => ({
    error: null,
    isError: false,
    isPending: false,
    isSuccess: false,
    reset: resetReset,
    mutateAsync: vi.fn(),
  }),
  useActivate: () => ({
    error: null,
    isError: false,
    isPending: false,
    isSuccess: false,
    reset: activateReset,
    mutateAsync: vi.fn(),
  }),
}))

function wrapperFor(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

afterEach(cleanup)

describe("R5: mở link mới trong cùng tab", () => {
  beforeEach(() => {
    resetReset.mockReset()
    activateReset.mockReset()
    tokenState.token = "tok-1"
  })

  it("ResetPage xóa lỗi của link cũ khi token đổi", async () => {
    const queryClient = new QueryClient()
    const { rerender } = render(<ResetPage />, { wrapper: wrapperFor(queryClient) })
    resetReset.mockClear()

    tokenState.token = "tok-2"
    rerender(<ResetPage />)

    await waitFor(() => expect(resetReset).toHaveBeenCalled())
  })

  it("ActivatePage xóa lỗi của link cũ khi token đổi", async () => {
    const queryClient = new QueryClient()
    const { rerender } = render(<ActivatePage />, { wrapper: wrapperFor(queryClient) })
    activateReset.mockClear()

    tokenState.token = "tok-2"
    rerender(<ActivatePage />)

    await waitFor(() => expect(activateReset).toHaveBeenCalled())
  })
})
