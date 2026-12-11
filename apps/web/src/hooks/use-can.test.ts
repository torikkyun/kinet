import { renderHook } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { canDo, useCan } from "@/hooks/use-can"

describe("canDo", () => {
  it("đọc boolean từ can", () => {
    expect(canDo({ can: { delete: true } }, "delete")).toBe(true)
    expect(canDo({ can: { delete: false } }, "delete")).toBe(false)
  })

  it("đọc danh sách hành động con từ can", () => {
    const resource = { can: { update: ["content", "state"] } }
    expect(canDo(resource, "update", "content")).toBe(true)
    expect(canDo(resource, "update", "assignee")).toBe(false)
    expect(canDo(resource, "update")).toBe(true)
  })

  it("không tự suy quyền khi thiếu can hoặc action", () => {
    expect(canDo(null, "update")).toBe(false)
    expect(canDo({}, "update")).toBe(false)
  })
})

describe("useCan", () => {
  it("trả hàm chỉ đọc can của resource", () => {
    const { result } = renderHook(() =>
      useCan({ can: { update: ["content"], delete: false } })
    )

    expect(result.current("update", "content")).toBe(true)
    expect(result.current("update", "state")).toBe(false)
    expect(result.current("delete")).toBe(false)
    expect(result.current("unknown")).toBe(false)
  })
})
