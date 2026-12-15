import type { ReactNode } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ApiError } from "@/api/client"
import { queryKeys } from "@/api/query-keys"
import { SetupPage } from "@/features/auth/setup-page"
import { i18n } from "@/lib/i18n"

const navigate = vi.hoisted(() => vi.fn())
const createSetupState = vi.hoisted(() => ({ error: undefined as unknown }))

vi.mock("@tanstack/react-router", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@tanstack/react-router")>()),
  useNavigate: () => navigate,
}))

vi.mock("@/components/locale-select", () => ({ LocaleSelect: () => null }))

vi.mock("@/hooks/use-setup-status", () => ({
  useSetupStatus: () => ({
    data: { closed: false, requires_token: false },
    isPending: false,
    isError: false,
  }),
}))

vi.mock("@/features/auth/hooks/use-auth-actions", () => ({
  useCreateSetup: () => ({
    get error() {
      return createSetupState.error
    },
    reset: vi.fn(),
    isError: true,
    isPending: false,
    mutateAsync: vi.fn(),
  }),
}))

function wrapperFor(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  }
}

describe("SetupPage (S9)", () => {
  beforeEach(() => {
    navigate.mockReset()
    createSetupState.error = undefined
  })

  it("SETUP_CLOSED đánh dấu cache đã đóng thay vì tự chuyển trang", async () => {
    const queryClient = new QueryClient()
    queryClient.setQueryData(queryKeys.setup, {
      closed: false,
      requires_token: false,
    })
    createSetupState.error = new ApiError(409, "SETUP_CLOSED")

    const { unmount } = render(<SetupPage />, {
      wrapper: wrapperFor(queryClient)
    })

    await waitFor(() =>
      expect(queryClient.getQueryData(queryKeys.setup)).toEqual({
        closed: true,
        requires_token: false,
      })
    )
    expect(navigate).not.toHaveBeenCalled()
    unmount()
  })

  it("marks the field named by params.errors[].loc", () => {
    const queryClient = new QueryClient()
    createSetupState.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "email"], type: "value_error" }]
    })

    render(<SetupPage />, { wrapper: wrapperFor(queryClient) })

    expect(screen.getByLabelText(i18n.t("setup.email")).getAttribute("aria-invalid")).toBe("true")
    expect(screen.getByLabelText(i18n.t("setup.name")).getAttribute("aria-invalid")).toBeNull()
  })
})
