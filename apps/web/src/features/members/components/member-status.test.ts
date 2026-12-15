import { describe, expect, it } from "vitest"

import { formatLocalDate } from "@/features/members/components/member-status"

describe("formatLocalDate (S1)", () => {
  it("formats the local date without a time", () => {
    expect(formatLocalDate("2026-12-11T23:30:00Z")).toBe("2026-12-12")
  })

  it("ignores missing and invalid dates", () => {
    expect(formatLocalDate(null)).toBeNull()
    expect(formatLocalDate("not-a-date")).toBeNull()
  })
})
