import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { describe, expect, it } from "vitest"

import en from "@/locales/en.json"
import vi from "@/locales/vi.json"

// Đọc thẳng bảng lỗi trong docs/api-contract.md để code mới không thể lọt.
const contract = readFileSync(resolve(process.cwd(), "../../docs/api-contract.md"), "utf8")

const CONTRACT_ERROR_CODES = [
  ...contract.matchAll(/^\|\s*\d{3}\s*\|\s*`([A-Z_]+)`\s*\|/gm),
].map((match) => match[1])

function flattenKeys(value: unknown, prefix = ""): string[] {
  if (!value || typeof value !== "object") return [prefix]
  return Object.entries(value).flatMap(([key, child]) =>
    flattenKeys(child, prefix ? `${prefix}.${key}` : key)
  )
}

describe("locales", () => {
  it("đọc được bảng mã lỗi trong docs/api-contract.md", () => {
    expect(CONTRACT_ERROR_CODES.length).toBeGreaterThan(20)
    expect(CONTRACT_ERROR_CODES).toContain("INVALID_CREDENTIALS")
    expect(CONTRACT_ERROR_CODES).toContain("TOKEN_INVALID")
  })

  it("vi và en có cùng bộ key", () => {
    expect(flattenKeys(en).sort()).toEqual(flattenKeys(vi).sort())
  })

  it("có errors.<CODE> cho mọi code trong docs/api-contract.md", () => {
    for (const code of CONTRACT_ERROR_CODES) {
      expect(vi.errors).toHaveProperty(code)
      expect(en.errors).toHaveProperty(code)
    }
  })

  it("không có errors key lạ ngoài contract", () => {
    const known = new Set([...CONTRACT_ERROR_CODES, "NETWORK", "UNKNOWN"])
    for (const code of Object.keys(vi.errors)) {
      expect(known.has(code)).toBe(true)
    }
  })
})
