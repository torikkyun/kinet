import { describe, expect, it } from "vitest"

import { suggestWorkspaceSlug } from "@/features/workspaces/workspace-form"

describe("suggestWorkspaceSlug", () => {
  it("normalizes Vietnamese names and separates words with hyphens", () => {
    expect(suggestWorkspaceSlug("  Đà Lạt — Kế hoạch 2026  ")).toBe("da-lat-ke-hoach-2026")
  })

  it("returns a valid fallback for names without a usable slug", () => {
    expect(suggestWorkspaceSlug("A")).toBe("workspace")
    expect(suggestWorkspaceSlug("東京")).toBe("workspace")
  })

  it("keeps suggestions within the API's maximum length", () => {
    const slug = suggestWorkspaceSlug("Long workspace name ".repeat(5))

    expect(slug).toMatch(/^[a-z0-9-]{2,40}$/)
  })
})
