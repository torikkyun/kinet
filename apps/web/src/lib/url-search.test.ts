import { describe, expect, it } from "vitest"

import { validateArchivedSearch, validateQuerySearch, validateRoleSearch } from "@/lib/url-search"

describe("validateArchivedSearch", () => {
  it("keeps archived only when it is true", () => {
    expect(validateArchivedSearch({ archived: true })).toEqual({ archived: true })
    expect(validateArchivedSearch({ archived: "true" })).toEqual({ archived: true })
    expect(validateArchivedSearch({ archived: "yes" })).toEqual({})
    expect(validateArchivedSearch({})).toEqual({})
  })
})

describe("validateQuerySearch", () => {
  it("keeps a non-empty string and drops anything else", () => {
    expect(validateQuerySearch({ q: "linh" })).toEqual({ q: "linh" })
    expect(validateQuerySearch({ q: "" })).toEqual({})
    expect(validateQuerySearch({ q: 42 })).toEqual({})
  })
})

describe("validateRoleSearch", () => {
  it("keeps a non-empty string and drops anything else", () => {
    expect(validateRoleSearch({ role: "abc" })).toEqual({ role: "abc" })
    expect(validateRoleSearch({ role: ["abc"] })).toEqual({})
  })
})
