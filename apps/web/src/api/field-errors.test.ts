import { describe, expect, it } from "vitest"

import { ApiError } from "@/api/client"
import { getApiFieldErrors } from "@/api/field-errors"

describe("getApiFieldErrors", () => {
  it("extracts body field paths and nested list fields", () => {
    const error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [
        { loc: ["body", "email"], type: "value_error" },
        { loc: ["body", "members", 0, "role_id"], type: "missing" },
        { loc: ["query", "limit"], type: "int_parsing" }
      ]
    })

    expect(getApiFieldErrors(error)).toEqual(new Set(["email", "members.0.role_id", "query.limit"]))
  })

  it("ignores non-validation and malformed errors", () => {
    expect(getApiFieldErrors(new ApiError(409, "CONFLICT"))).toEqual(new Set())
    expect(
      getApiFieldErrors(
        new ApiError(422, "VALIDATION_FAILED", {
          errors: [{ loc: null }, { loc: ["body", {}, "email"] }, null]
        })
      )
    ).toEqual(new Set())
  })
})
