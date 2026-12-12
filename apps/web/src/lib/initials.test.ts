import { describe, expect, it } from "vitest"

import { initials } from "@/lib/initials"

describe("initials (S3)", () => {
  it("lấy chữ đầu của họ và tên", () => {
    expect(initials("Linh")).toBe("L")
    expect(initials("Nguyễn Thu Linh")).toBe("NL")
  })

  it("không lặp chữ khi chỉ có một từ hoặc là email", () => {
    expect(initials("a@b.co")).toBe("A")
    expect(initials("")).toBe("")
  })
})
