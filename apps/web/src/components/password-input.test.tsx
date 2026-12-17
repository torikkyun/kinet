import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { Field, FieldLabel } from "@/components/ui/field"
import { PasswordInput } from "@/components/password-input"
import "@/lib/i18n"
import { i18n } from "@/lib/i18n"

afterEach(cleanup)

describe("PasswordInput", () => {
  beforeEach(() => {
    i18n.changeLanguage("vi")
  })

  it("toggles visibility with a translated accessible label", () => {
    render(
      <Field>
        <FieldLabel htmlFor="password">Mật khẩu</FieldLabel>
        <PasswordInput
          id="password"
          value="secret"
          onValueChange={() => {}}
          autoComplete="new-password"
        />
      </Field>,
    )

    const input = screen.getByLabelText("Mật khẩu") as HTMLInputElement
    const toggle = screen.getByRole("button", {
      name: i18n.t("common.togglePasswordVisibility"),
    })

    expect(input.type).toBe("password")
    expect(toggle.getAttribute("aria-pressed")).toBe("false")
    fireEvent.click(toggle)
    expect(input.type).toBe("text")
    expect(toggle.getAttribute("aria-pressed")).toBe("true")
    fireEvent.click(toggle)
    expect(input.type).toBe("password")
    expect(toggle.getAttribute("aria-pressed")).toBe("false")
  })

  it("keeps input validation and autocomplete attributes", () => {
    render(
      <Field>
        <FieldLabel htmlFor="invalid-password">Password</FieldLabel>
        <PasswordInput
          id="invalid-password"
          value=""
          onValueChange={() => {}}
          autoComplete="current-password"
          aria-invalid="true"
        />
      </Field>,
    )

    const input = screen.getByLabelText("Password")
    expect(input.getAttribute("aria-invalid")).toBe("true")
    expect(input.getAttribute("autocomplete")).toBe("current-password")
  })

  it("uses the English translated toggle label", () => {
    i18n.changeLanguage("en")
    render(
      <Field>
        <FieldLabel htmlFor="password">Password</FieldLabel>
        <PasswordInput id="password" value="" onValueChange={() => {}} />
      </Field>,
    )

    expect(
      screen.getByRole("button", {
        name: i18n.t("common.togglePasswordVisibility"),
      }),
    ).toBeTruthy()
  })
})
