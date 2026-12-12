import { describe, expect, it } from "vitest"

import { internalPath, isAuthPath } from "@/lib/redirect"

describe("internalPath", () => {
  it("nhận đường dẫn nội bộ", () => {
    expect(internalPath("/")).toBe("/")
    expect(internalPath("/w/acme/members")).toBe("/w/acme/members")
    expect(internalPath("/w/acme?tab=1")).toBe("/w/acme?tab=1")
  })

  it("từ chối URL tuyệt đối và dạng //host", () => {
    expect(internalPath("https://evil.example")).toBeNull()
    expect(internalPath("//evil.example")).toBeNull()
    expect(internalPath("/\\evil.example")).toBeNull()
    expect(internalPath("javascript:alert(1)")).toBeNull()
    expect(internalPath("login")).toBeNull()
    expect(internalPath(null)).toBeNull()
    expect(internalPath(42)).toBeNull()
  })
})

describe("isAuthPath", () => {
  it("nhận các trang đăng nhập công khai", () => {
    expect(isAuthPath("/login")).toBe(true)
    expect(isAuthPath("/reset")).toBe(true)
    expect(isAuthPath("/activate")).toBe(true)
    expect(isAuthPath("/w/acme")).toBe(false)
  })
})
