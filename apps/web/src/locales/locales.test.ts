import { describe, expect, it } from "vitest"

import en from "@/locales/en.json"
import vi from "@/locales/vi.json"

// Bảng lỗi trong docs/api-contract.md (mục "Lỗi"); thêm code mới thì thêm vào đây.
const CONTRACT_ERROR_CODES = [
  "BAD_REQUEST",
  "UNAUTHENTICATED",
  "FORBIDDEN",
  "ORIGIN_FORBIDDEN",
  "NOT_FOUND",
  "METHOD_NOT_ALLOWED",
  "CONFLICT",
  "VALIDATION_FAILED",
  "INTERNAL_ERROR",
] as const

function flattenKeys(value: unknown, prefix = ""): string[] {
  if (!value || typeof value !== "object") return [prefix]
  return Object.entries(value).flatMap(([key, child]) =>
    flattenKeys(child, prefix ? `${prefix}.${key}` : key)
  )
}

describe("locales", () => {
  it("vi và en có cùng bộ key", () => {
    expect(flattenKeys(en).sort()).toEqual(flattenKeys(vi).sort())
  })

  it("có errors.<CODE> cho mọi code trong docs/api-contract.md", () => {
    for (const code of CONTRACT_ERROR_CODES) {
      expect(vi.errors).toHaveProperty(code)
      expect(en.errors).toHaveProperty(code)
    }
  })
})
