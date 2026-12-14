import { describe, expect, it } from "vitest"

import { projectUpdateFromForm, suggestProjectKey } from "@/features/workspaces/project-form"

describe("suggestProjectKey", () => {
  it("removes Vietnamese diacritics and limits keys to ten characters", () => {
    expect(suggestProjectKey("Chiến dịch QA")).toBe("CHIENDICHQ")
  })

  it("suggests a valid key when the name starts with a digit or has one character", () => {
    expect(suggestProjectKey("123 launch")).toBe("P123LAUNCH")
    expect(suggestProjectKey("A")).toBe("A1")
    expect(suggestProjectKey("—")).toBe("")
  })
})

describe("projectUpdateFromForm", () => {
  it("sends only changed fields and clears empty nullable fields", () => {
    const project = {
      name: "Alpha",
      description: "First release",
      start_date: "2026-01-01",
      target_date: "2026-12-31",
    }

    expect(
      projectUpdateFromForm(project, {
        name: "Alpha",
        description: " ",
        start_date: "",
        target_date: "2026-12-31",
      }),
    ).toEqual({ description: null, start_date: null })
  })

  it("does not send fields that are unchanged", () => {
    const project = {
      name: "Alpha",
      description: null,
      start_date: null,
      target_date: null,
    }

    expect(
      projectUpdateFromForm(project, {
        name: "Alpha",
        description: "",
        start_date: "",
        target_date: "",
      }),
    ).toEqual({})
  })
})
