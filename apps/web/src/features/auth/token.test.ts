import { describe, expect, it } from "vitest"

import { parseTokenHash } from "@/features/auth/token"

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
