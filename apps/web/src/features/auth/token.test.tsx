import { StrictMode, type ReactNode } from "react"
import { act, cleanup, renderHook, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { parseTokenHash, useHashToken } from "@/features/auth/token"

function StrictWrapper({ children }: { children: ReactNode }) {
  return <StrictMode>{children}</StrictMode>
}

afterEach(cleanup)

describe("parseTokenHash", () => {
  it("đọc token từ hash", () => {
    expect(parseTokenHash("#token=abc123")).toBe("abc123")
    expect(parseTokenHash("#other=1&token=abc123")).toBe("abc123")
  })

  it("trả null khi thiếu hoặc rỗng", () => {
    expect(parseTokenHash("")).toBeNull()
    expect(parseTokenHash("#")).toBeNull()
    expect(parseTokenHash("#token=")).toBeNull()
    expect(parseTokenHash("#other=1")).toBeNull()
  })
})

describe("useHashToken (S10)", () => {
  beforeEach(() => {
    window.history.replaceState(null, "", "/reset")
  })

  it("giữ token sau khi StrictMode chạy effect hai lần và xóa hash", async () => {
    window.location.hash = "#token=abc"
    const { result } = renderHook(() => useHashToken(), { wrapper: StrictWrapper })

    expect(result.current.token).toBe("abc")
    await waitFor(() => expect(window.location.hash).toBe(""))
    expect(result.current.token).toBe("abc")
  })

  it("nhận token mới khi hashchange rồi xóa hash", async () => {
    const { result } = renderHook(() => useHashToken(), { wrapper: StrictWrapper })
    expect(result.current.token).toBeNull()

    act(() => {
      window.history.pushState(null, "", "/reset#token=moi")
    })
    expect(window.location.hash).toBe("#token=moi")
    act(() => {
      window.dispatchEvent(new Event("hashchange"))
    })

    await waitFor(() => expect(result.current.token).toBe("moi"))
    await waitFor(() => expect(window.location.hash).toBe(""))
  })
})
