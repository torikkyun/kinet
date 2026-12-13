import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { ApiError } from "@/api/client"
import { ErrorAlert } from "@/components/error-alert"
import "@/lib/i18n"

describe("ErrorAlert (S1)", () => {
  it("câu riêng thay câu chung, không in cả hai", () => {
    render(
      <ErrorAlert
        error={new ApiError(401, "INVALID_CREDENTIALS")}
        hint="Câu riêng cho trường hợp này."
      />
    )

    expect(screen.getByText("Câu riêng cho trường hợp này.")).toBeTruthy()
    expect(screen.queryByText("Email hoặc mật khẩu không đúng.")).toBeNull()
  })
})
