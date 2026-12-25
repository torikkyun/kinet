import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { ApiError } from "@/api/client"
import type { Me } from "@/api/endpoints/auth"
import { ProfileForm } from "@/features/account/components/profile-form"
import { i18n } from "@/lib/i18n"

const profileState = vi.hoisted(() => ({ error: null as unknown }))

vi.mock("@/hooks/use-update-profile", () => ({
  useUpdateProfile: () => ({
    error: profileState.error,
    isError: profileState.error !== null,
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

describe("ProfileForm save button", () => {
  afterEach(cleanup)

  it("stays disabled until the name or language changes", () => {
    profileState.error = null
    render(<ProfileForm me={user} />)

    const save = screen.getByRole("button", { name: i18n.t("account.save") })
    expect(save.hasAttribute("disabled")).toBe(true)

    fireEvent.change(screen.getByLabelText(i18n.t("account.name")), { target: { value: "Renamed" } })
    expect(save.hasAttribute("disabled")).toBe(false)
  })

  it("ignores spaces the server would trim from the name", () => {
    profileState.error = null
    render(<ProfileForm me={user} />)

    fireEvent.change(screen.getByLabelText(i18n.t("account.name")), { target: { value: user.name + "   " } })

    expect(screen.getByRole("button", { name: i18n.t("account.save") }).hasAttribute("disabled")).toBe(true)
  })
})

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

  it("points the invalid name input at its visible error text", () => {
    render(<ProfileForm me={user} />)

    const name = screen.getByLabelText(i18n.t("account.name"))
    const describedBy = name.getAttribute("aria-describedby") ?? ""
    expect(describedBy).not.toBe("")
    expect(document.getElementById(describedBy)?.textContent).toBe(i18n.t("errors.VALIDATION_FAILED"))
  })

  it("points the invalid locale trigger at its visible error text", () => {
    profileState.error = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "locale"], type: "enum" }]
    })

    render(<ProfileForm me={user} />)

    const locale = screen.getByRole("combobox", { name: /Ngôn ngữ/ })
    const describedBy = locale.getAttribute("aria-describedby") ?? ""
    expect(document.getElementById(describedBy)?.textContent).toBe(i18n.t("errors.VALIDATION_FAILED"))
  })
})
