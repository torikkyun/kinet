import { describe, expect, it } from "vitest"

import { ApiError } from "@/api/client"
import { apiErrorMessage } from "@/api/error-message"
import { i18n } from "@/lib/i18n"

const t = i18n.t.bind(i18n)

describe("apiErrorMessage", () => {
  it("dịch code đã biết", () => {
    const message = apiErrorMessage(new ApiError(401, "UNAUTHENTICATED"), t)

    expect(message).toBe(t("errors.UNAUTHENTICATED"))
    expect(message).not.toBe(t("errors.UNKNOWN"))
  })

  it("dùng errors.UNKNOWN cho code lạ", () => {
    expect(apiErrorMessage(new ApiError(418, "SOMETHING_NEW"), t)).toBe(t("errors.UNKNOWN"))
  })

  it("dùng errors.NETWORK cho lỗi không phải ApiError", () => {
    expect(apiErrorMessage(new Error("Failed to fetch"), t)).toBe(t("errors.NETWORK"))
    expect(apiErrorMessage("network error", t)).toBe(t("errors.NETWORK"))
  })
})
