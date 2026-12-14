import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { ApiError } from "@/api/client"
import type { Me } from "@/api/endpoints/auth"
import { ProfileForm } from "@/features/account/components/profile-form"
import { i18n } from "@/lib/i18n"

const profileState = vi.hoisted(() => ({ error: null as unknown }))

vi.mock("@/hooks/use-update-profile", () => ({
  useUpdateProfile: () => ({
    error: profileState.error,
    isError: true,
    isPending: false,
    isSuccess: false,
    mutateAsync: vi.fn(),
    reset: vi.fn()
  })
}))

const user: Me = {
  id: "user-1",
  email: "person@example.com",
  name: "Person",
  is_godmode: false,
  kind: "human",
  locale: "vi",
  status: "active"
}

describe("ProfileForm field validation", () => {
  afterEach(cleanup)

  beforeEach(() => {
    profileState.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "name"], type: "string_too_long" }]
    })
  })

  it("shows a server validation error on the matching profile field", () => {
    render(<ProfileForm me={user} />)

    expect(screen.getByLabelText(i18n.t("account.name")).getAttribute("aria-invalid")).toBe("true")
    expect(screen.getByLabelText(i18n.t("account.email")).getAttribute("aria-invalid")).toBeNull()
  })

  it("marks the locale field invalid without marking the email field", () => {
    profileState.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "locale"], type: "enum" }]
    })

    render(<ProfileForm me={user} />)

    const email = screen.getByLabelText(i18n.t("account.email"))
    const locale = screen.getByRole("combobox", { name: /Ngôn ngữ/ })
    expect(email.closest("[data-invalid]")).toBeNull()
    expect(locale.getAttribute("aria-invalid")).toBe("true")
    expect(locale.closest("[data-invalid]")).not.toBeNull()
  })
})
