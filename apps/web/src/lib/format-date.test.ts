import { describe, expect, it } from "vitest"

import { formatDate, formatDateTime } from "@/lib/format-date"

// The suite pins TZ to Asia/Ho_Chi_Minh (vitest.config.ts), so a negative-offset check
// cannot run here; a calendar date is built from its parts, so it never shifts day.
describe("formatDate", () => {
  it("shows a calendar date on its own day, in the chosen language", () => {
    expect(formatDate("2026-12-01", "vi")).toBe("01/12/2026")
    expect(formatDate("2026-12-01", "en-US")).toBe("12/01/2026")
  })

  it("shows an instant as its local date", () => {
    expect(formatDate("2026-12-11T23:30:00Z", "vi")).toBe("12/12/2026")
  })

  it("ignores missing and invalid values", () => {
    expect(formatDate(null, "vi")).toBeNull()
    expect(formatDate("", "vi")).toBeNull()
    expect(formatDate("not-a-date", "vi")).toBeNull()
  })
})

describe("formatDateTime", () => {
  it("shows day and minutes, and seconds only when asked", () => {
    expect(formatDateTime("2026-12-20T03:00:00Z", "vi")).toBe("20/12/2026 10:00")
    expect(formatDateTime("2026-12-20T03:00:05Z", "vi", { seconds: true })).toBe("20/12/2026 10:00:05")
  })

  it("ignores missing and invalid values", () => {
    expect(formatDateTime(undefined, "vi")).toBeNull()
    expect(formatDateTime("not-a-date", "vi")).toBeNull()
  })
})
